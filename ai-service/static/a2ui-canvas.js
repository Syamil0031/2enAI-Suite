/**
 * PLAUD Transcript Editor, VTT File Card & Live AI Queue Workspace for LibreChat
 * Production UI: unified neutral charcoal tokens, monochrome SVG icon system,
 * zero emojis / raw Unicode glyphs, and XSS-safe DOM rendering.
 */
(function () {
  if (window.__PLAUD_A2UI_CANVAS_LOADED__) return;
  window.__PLAUD_A2UI_CANVAS_LOADED__ = true;

  const API_BASE = "http://localhost:8000";
  const RSI_API_BASE = "http://localhost:8002";
  const CANVAS_URL_RE = /\/api\/v1\/canvas\/([a-zA-Z0-9_-]{6,32})\/surface/;
  const LANG_STORAGE_KEY = "plaud_ui_lang";

  const translations = {
    en: {
      langSwitchAria: "Switch interface language",
      // Canvas Header & Views
      editorTitle: "Transcript Editor",
      minutesPreviewTitle: "Meeting Minutes Preview",
      pdfPreviewTitle: "PDF Preview",
      segmentsCount: "{count} segments",
      closePanel: "Close panel",
      close: "Close",
      // Audio Player
      originalRecording: "Original Recording",
      waveformAria: "Interactive audio waveform",
      playPause: "Play / Pause",
      playbackSpeed: "Playback speed",
      mute: "Mute",
      unmute: "Unmute",
      // Speakers & Segments
      speakersHeading: "Speaker Mapping",
      speakerPlaceholder: "New speaker name...",
      renameBtn: "Rename All",
      speakerRenamedNotice: "Speaker '{oldName}' renamed to '{newName}' ({count} segments). Click 'Save to Nextcloud' to save.",
      speakerMergedNotice: "Merged '{oldName}' into '{newName}' ({count} segments updated). Click 'Save to Nextcloud' to save.",
      speakerUndoBtn: "Undo Rename",
      speakerUndoneNotice: "Reverted last speaker rename.",
      speakerSegmentsCount: "{count} seg",
      speakerPlaySample: "Play Sample",
      speakerStopSample: "Stop",
      speakerNoAudioSample: "Audio unavailable for sample playback",
      speakerRoleNone: "Role (optional)",
      speakerRoleChair: "Chairperson",
      speakerRoleSecretary: "Secretary",
      speakerRoleMember: "Member",
      speakerRolePresenter: "Presenter",
      speakerAddNewOption: "+ New speaker...",
      speakerEmptyState: "No speaker labels detected. Edit a segment below to add one.",
      segmentsHeading: "Segments",
      findReplaceBtn: "Find & Replace",
      addSegmentBtn: "Add Segment",
      rsiNormalizeBtn: "Normalize (RSI)",
      rsiNormalizingBtn: "Normalizing...",
      rsiUndoBtn: "Undo RSI",
      rsiKamusBtn: "RSI Kamus",
      rsiOfflineNotice: "RSI service offline (port 8002)",
      rsiNoChanges: "No dialect/OCR changes needed.",
      rsiAutoFixedSummary: "{count} auto-fixed ({examples})",
      rsiAccept: "Accept",
      rsiReject: "Reject",
      rsiApprove: "Approve",
      rsiBlock: "Block",
      rsiDelete: "Delete",
      rsiConfirmDelete: "Confirm?",
      rsiCancelDelete: "Cancel",
      rsiDeleting: "Deleting...",
      rsiDeletedNotice: 'Deleted: "{label}"',
      rsiUndoDelete: "Undo",
      rsiRestoring: "Restoring...",
      rsiDeleteFailed: "Failed to delete item. Check if RSI service (:8002) is running.",
      rsiUndoFailed: "Failed to restore item. Please try Undo again.",
      rsiKamusTitle: "RSI Dictionary & Growth",
      rsiVerified: "Verified",
      rsiCandidates: "Candidates",
      rsiBlocked: "Blocked",
      rsiLearningEvents: "Learning Events",
      rsiAll: "All",
      rsiSearchPlaceholder: "Search source or target...",
      rsiAddRuleHeading: "Quick Add Rule",
      rsiSourcePlaceholder: "Source term (e.g. ayor)",
      rsiTargetPlaceholder: "Target term (e.g. air)",
      rsiCategoryPlaceholder: "Category (e.g. dialect)",
      rsiAddRuleBtn: "Add Rule",
      rsiNoRules: "No rules match the current filter.",
      rsiTabRules: "Rules",
      rsiTabGoldenSet: "Golden Set",
      rsiGoldenSetCount: "Golden Set",
      rsiEditReduction: "Edit Trend",
      rsiAutoGolden: "Auto-Golden",
      rsiThresholdTunes: "Threshold Tunes",
      rsiHallucinationsBlocked: "Guardrail Blocked",
      rsiGoldenAddPlaceholder: "Add clean reference sentence...",
      rsiGoldenNotesPlaceholder: "Notes (optional)",
      rsiGoldenAddBtn: "Add Golden",
      rsiGoldenEmpty: "No golden sentences yet.",
      rsiReplayBtn: "Replay",
      rsiReplayPassed: "Replay Passed",
      rsiReplayBlocked: "Replay Blocked ({count})",
      rsiForceApprove: "Force Approve",
      findPlaceholder: "Find...",
      findAria: "Find text in segments",
      replacePlaceholder: "Replace with...",
      replaceAria: "Replacement text",
      matchesCount: "{count} matches",
      matchesReplaced: "{count} matches replaced",
      replaceAllBtn: "Replace All",
      segmentSpeakerAria: "Segment speaker name",
      deleteSegment: "Delete segment",
      minusHalfSec: "Subtract 0.5 seconds",
      plusHalfSec: "Add 0.5 seconds",
      minusHalfSecStartAria: "Subtract 0.5 seconds from start time",
      plusHalfSecStartAria: "Add 0.5 seconds to start time",
      minusHalfSecEndAria: "Subtract 0.5 seconds from end time",
      plusHalfSecEndAria: "Add 0.5 seconds to end time",
      playFromSegmentStart: "Play from segment start",
      previewLastSegment: "Preview last 1.5s of segment",
      timestampOptions: "Timestamp options",
      startTime: "Start Time",
      endTime: "End Time",
      startLabel: "Start:",
      endLabel: "End:",
      startTimestampAria: "Start timestamp",
      endTimestampAria: "End timestamp",
      saveTimestamp: "Save timestamp",
      cancel: "Cancel",
      closeTimestampOptions: "Close timestamp options",
      segmentTextAria: "Segment text",
      // Minutes Preview
      meetingMinutesFallback: "Meeting Minutes",
      discussionsHeading: "Matters Discussed",
      decisionsHeading: "Meeting Decisions",
      actionItemsHeading: "Follow-up Actions",
      colAction: "Action",
      colOwner: "Assignee",
      colTarget: "Target / Status",
      pastRefTooltip: "Past Reference",
      pastRefHeaderBtn: "🔍 Past Ref",
      ragRefTitle: "Past Meeting References (Nextcloud RAG)",
      ragRefSearchPlaceholder: "Refine topic or search past meeting minutes...",
      ragRefSearchBtn: "Search",
      ragRefSearching: "Searching past meeting references...",
      ragRefEmpty: "No past references found",
      ragRefOffline: "RAG service unavailable",
      ragRefOpenPdf: "Open PDF",
      ragRefMatchLabel: "Match",
      ragRefQueryAria: "Search past meeting references",
      ragSearchRailTooltip: "RAG Search",
      ragSearchTitle: "RAG+ Smart Archive Search",
      ragSearchSubtitle: "Role-Scoped Nextcloud Semantic Archive",
      ragSearchPlaceholder: "Search past meeting minutes, topics, decisions, or keywords...",
      ragSearchColdStart: "Warming up embedding model (cold start may take up to 30s)...",
      ragSearchInitialHint: "Enter a topic, decision, project name, or keyword to search archived meeting minutes.",
      ragSearchResultsCount: "{count} matching document(s)",
      // Footer & Actions
      saveToNextcloud: "Save to Nextcloud",
      saveToNextcloudTitle: "Save changes to Nextcloud",
      saving: "Saving...",
      downloadVtt: "Download VTT",
      unsavedChanges: "Unsaved changes",
      downloadPdf: "Download PDF",
      downloadDocx: "Download DOCX",
      openNewTab: "Open in New Tab",
      reviewTranscript: "Review Transcript",
      // Status & Dialogs
      confirmSwitchUnsaved: "You have unsaved changes. Switch transcript without saving?",
      loadingTranscript: "Loading transcript...",
      failedLoadTranscript: "Failed to load transcript: {error}",
      generatingMinutes: "Generating Meeting Minutes...",
      savingToNextcloud: "Saving changes to Nextcloud...",
      savedToNextcloud: "Changes saved to Nextcloud.",
      actionSucceeded: "Action completed successfully.",
      errorPrefix: "Error: {error}",
      // Chat Cards & Previews
      transcriptPreview: "Transcript Preview",
      previewPdfTitle: "Preview PDF",
      previewBtn: "Preview",
      downloadBtn: "Download",
      // AI Queue Workspace
      aiQueue: "AI Queue",
      concurrentTasks: "{count} concurrent task(s)",
      liveBadge: "Live",
      glossaryTitle: "Company Glossary",
      glossaryShort: "Glossary",
      glossarySubtitle: "Staff names, clients, or official acronyms to improve transcript and minutes accuracy.",
      glossaryPlaceholder: "Add terms (separate with commas for multiple)...",
      glossaryInputAria: "Add company glossary terms",
      glossaryTermsCount: "{count} terms",
      glossaryEmpty: "No terms saved.",
      glossaryRemove: "Remove term",
      glossaryLoading: "Loading...",
      glossaryLoadFailed: "Failed to load glossary.",
      glossarySaved: "Saved",
      glossarySaveFailed: "Failed to save terms.",
      addBtn: "Add",
      refreshQueueTitle: "Refresh queue status",
      refreshBtn: "Refresh",
      refreshingBtn: "Refreshing...",
      backToChatTitle: "Back to chat",
      backBtn: "Back",
      metricProcessing: "Processing",
      metricQueued: "In Queue",
      metricRecent: "Recently Completed",
      waitingCount: "{count} waiting",
      tasksCount: "{count} tasks",
      noActiveTask: "No active task",
      noQueuedTask: "No queued tasks",
      cancelTask: "Cancel task",
      cancelQueuedTask: "Cancel queued task",
      filterRecentAria: "Filter recent records",
      filterAll: "All ({count})",
      filterCompleted: "Completed ({count})",
      filterFailed: "Failed ({count})",
      noCompletedRecords: "No completed records",
      noFailedRecords: "No failed records",
      noRecentRecords: "No recent records",
      statusCompleted: "Completed",
      statusCancelled: "Cancelled",
      statusFailed: "Failed",
      reviewBtn: "Review",
      reviewTranscriptTitle: "Review transcript",
      downloadVttTitle: "Download VTT",
      previewFileTitle: "Preview {filename}",
      downloadPdfTitle: "Download PDF",
      downloadDocxTitle: "Download DOCX",
      retryTaskTitle: "Retry task",
      retryBtn: "Retry",
      deleteRecordTitle: "Delete record",
      requestFailedHttp: "Request failed (HTTP {status})",
      queueServerUnreachable: "Failed to reach the AI queue server.",
      queueRefreshFailedHttp: "Failed to refresh queue status (HTTP {status}).",
      almostDone: "Almost done...",
      etaSec: "~{s}s left",
      etaMinSec: "~{m}m {s}s left",
      etaHourMin: "~{h}h {m}m left",
      defaultTaskType: "AI Task",
      defaultStageTranscribing: "Transcribing",
      defaultStageWaiting: "Waiting",
      defaultDocumentName: "document",
      processingSteps: "Processing steps",
      toggleProcessingSteps: "Toggle processing steps",
      inlineActionProcessMeetingRunning: "Preparing meeting minutes",
      inlineActionProcessMeetingDone: "Prepared meeting minutes",
      inlineActionTranscribeVttRunning: "Transcribing audio to VTT",
      inlineActionTranscribeVttDone: "Transcribed audio to VTT",
      inlineActionListFilesRunning: "Checking uploaded meeting files",
      inlineActionListFilesDone: "Checked uploaded meeting files",
      inlineActionKrisaDocRunning: "Preparing KRISA document...",
      inlineActionKrisaDocDone: "Prepared KRISA document",
      // Live Pending Job Hydration
      pendingJobQueued: "Your file is in queue (#{pos}) and will be processed in the background...",
      pendingJobProcessing: "Your file is being processed in the background...",
      pendingJobAutoUpdateHint: "This message will update automatically once completed.",
      pendingJobFailed: "Background processing failed: {error}",
      pendingJobCancelled: "Background processing was cancelled.",
      pendingJobFileLabel: "File:",
      pendingJobDownloadVttLabel: "Download VTT:",
      pendingJobOpenCanvas: "Open A2UI Canvas",
      pendingJobDurationLangSeg: "{duration}s, language: {lang}, {count} segments",
      pendingJobCancelHintBefore: "Want to cancel? Click Cancel or manage it in ",
      pendingJobCancelHintAfter: ".",
      pendingJobCancelling: "Cancelling...",
      composerLockMessage:
        "A task is currently running in this chat. Wait for it to finish, cancel it above, or start a New Chat for another file.",
      composerLockNewChat: "New Chat",
      composerLockViewQueue: "View in AI Queue",
      // Quick-Fill 5W1H (Agent 2 Minutes Only)
      qfTitle: "Quick-Fill 5W1H",
      qfMissingBadge: "Missing",
      qfDetectedBadge: "✓ Detected",
      qfFilterMissingOnly: "Missing Only",
      qfFilterShowAll: "Show All 5W1H",
      qfLabelWhat: "What / Title",
      qfLabelWhenDate: "When / Date",
      qfLabelWhenTime: "When / Time",
      qfLabelWhere: "Where / Venue or Platform",
      qfLabelWho: "Who / Chairperson",
      qfActionItemsHeading: "Section 4: Missing Assignees / Deadlines",
      qfColWho: "Assignee (Who)",
      qfColWhen: "Deadline (When)",
      qfApplyBtn: "Apply & Regenerate PDF/DOCX",
      qfApplyingBtn: "Regenerating...",
      qfResetBtn: "Reset",
      qfAllComplete: "All 5W1H fields are filled.",
      qfSuccessNotice: "5W1H updated and PDF/DOCX regenerated.",
      templateLabel: "Template",
      templateDefaultOption: "Default SV / DBP Official Format",
      templateUploadBtn: "Upload Template (.docx)",
      templateUploading: "Uploading template...",
      templateUploadSuccess: "Template uploaded: {name}",
      templateUploadError: "Template upload failed: {error}",
      qfErrorNotice: "Failed to update 5W1H: {error}",
      qfLivePreviewBadge: "Live Preview",
      qfMetaDateTime: "Date / Time",
      qfMetaVenue: "Venue / Platform",
      qfMetaChair: "Chairperson",
    },
    bm: {
      langSwitchAria: "Tukar bahasa antaramuka",
      // Canvas Header & Views
      editorTitle: "Editor Transkrip",
      minutesPreviewTitle: "Pratonton Minit Mesyuarat",
      pdfPreviewTitle: "Pratonton PDF",
      segmentsCount: "{count} segmen",
      closePanel: "Tutup panel",
      close: "Tutup",
      // Audio Player
      originalRecording: "Audio Rakaman Asal",
      waveformAria: "Gelombang audio interaktif",
      playPause: "Main / Jeda",
      playbackSpeed: "Kelajuan main balik",
      mute: "Senyapkan",
      unmute: "Nyahsenyap",
      // Speakers & Segments
      speakersHeading: "Pemetaan Penutur",
      speakerPlaceholder: "Nama penutur baharu...",
      renameBtn: "Tukar Semua",
      speakerRenamedNotice: "Penutur '{oldName}' ditukar kepada '{newName}' ({count} segmen). Klik 'Simpan ke Nextcloud' untuk menyimpan.",
      speakerMergedNotice: "Penutur '{oldName}' digabung ke '{newName}' ({count} segmen dikemas kini). Klik 'Simpan ke Nextcloud' untuk menyimpan.",
      speakerUndoBtn: "Batal Tukar Nama",
      speakerUndoneNotice: "Pertukaran nama penutur terakhir telah dibatalkan.",
      speakerSegmentsCount: "{count} segmen",
      speakerPlaySample: "Dengar Sampel",
      speakerStopSample: "Henti",
      speakerNoAudioSample: "Audio tidak tersedia untuk sampel",
      speakerRoleNone: "Peranan (pilihan)",
      speakerRoleChair: "Pengerusi",
      speakerRoleSecretary: "Setiausaha",
      speakerRoleMember: "Ahli",
      speakerRolePresenter: "Pembentang",
      speakerAddNewOption: "+ Penutur baharu...",
      speakerEmptyState: "Tiada label penutur dikesan. Sunting segmen di bawah untuk menambah.",
      segmentsHeading: "Segmen",
      findReplaceBtn: "Cari & Ganti",
      addSegmentBtn: "Tambah Segmen",
      rsiNormalizeBtn: "Normalisasi (RSI)",
      rsiNormalizingBtn: "Menormalisasi...",
      rsiUndoBtn: "Batal RSI",
      rsiKamusBtn: "RSI Kamus",
      rsiOfflineNotice: "Perkhidmatan RSI luar talian (port 8002)",
      rsiNoChanges: "Tiada pembetulan dialek/OCR diperlukan.",
      rsiAutoFixedSummary: "{count} dibaiki automatik ({examples})",
      rsiAccept: "Terima",
      rsiReject: "Tolak",
      rsiApprove: "Luluskan",
      rsiBlock: "Sekat",
      rsiDelete: "Padam",
      rsiConfirmDelete: "Sahkan?",
      rsiCancelDelete: "Batal",
      rsiDeleting: "Memadam...",
      rsiDeletedNotice: 'Dipadam: "{label}"',
      rsiUndoDelete: "Batal Padam",
      rsiRestoring: "Memulihkan...",
      rsiDeleteFailed: "Gagal memadam item. Sila semak sama ada servis RSI (:8002) aktif.",
      rsiUndoFailed: "Gagal memulihkan item. Sila cuba Batal Padam sekali lagi.",
      rsiKamusTitle: "Kamus & Pertumbuhan RSI",
      rsiVerified: "Disahkan",
      rsiCandidates: "Calon",
      rsiBlocked: "Disekat",
      rsiLearningEvents: "Peristiwa Belajar",
      rsiAll: "Semua",
      rsiSearchPlaceholder: "Cari istilah asal atau sasaran...",
      rsiAddRuleHeading: "Tambah Peraturan Pantas",
      rsiSourcePlaceholder: "Istilah asal (cth. ayor)",
      rsiTargetPlaceholder: "Istilah sasaran (cth. air)",
      rsiCategoryPlaceholder: "Kategori (cth. dialect)",
      rsiAddRuleBtn: "Tambah Peraturan",
      rsiNoRules: "Tiada peraturan sepadan dengan penapis.",
      rsiTabRules: "Peraturan",
      rsiTabGoldenSet: "Set Emas",
      rsiGoldenSetCount: "Set Emas",
      rsiEditReduction: "Trend Suntingan",
      rsiAutoGolden: "Set Emas Auto",
      rsiThresholdTunes: "Talaan Ambang",
      rsiHallucinationsBlocked: "Halusinasi Disekat",
      rsiGoldenAddPlaceholder: "Tambah ayat rujukan bersih...",
      rsiGoldenNotesPlaceholder: "Nota (pilihan)",
      rsiGoldenAddBtn: "Tambah Set Emas",
      rsiGoldenEmpty: "Tiada ayat rujukan lagi.",
      rsiReplayBtn: "Uji Semula",
      rsiReplayPassed: "Lulus Uji",
      rsiReplayBlocked: "Disekat ({count})",
      rsiForceApprove: "Paksa Lulus",
      findPlaceholder: "Cari...",
      findAria: "Cari teks dalam segmen",
      replacePlaceholder: "Ganti dengan...",
      replaceAria: "Teks pengganti",
      matchesCount: "{count} padanan",
      matchesReplaced: "{count} padanan diganti",
      replaceAllBtn: "Ganti Semua",
      segmentSpeakerAria: "Nama penutur segmen",
      deleteSegment: "Padam segmen",
      minusHalfSec: "Tolak 0.5 saat",
      plusHalfSec: "Tambah 0.5 saat",
      minusHalfSecStartAria: "Tolak 0.5 saat mula",
      plusHalfSecStartAria: "Tambah 0.5 saat mula",
      minusHalfSecEndAria: "Tolak 0.5 saat tamat",
      plusHalfSecEndAria: "Tambah 0.5 saat tamat",
      playFromSegmentStart: "Main dari mula segmen",
      previewLastSegment: "Semak 1.5s terakhir segmen",
      timestampOptions: "Pilihan cap masa",
      startTime: "Masa Mula",
      endTime: "Masa Tamat",
      startLabel: "Mula:",
      endLabel: "Tamat:",
      startTimestampAria: "Cap masa mula",
      endTimestampAria: "Cap masa tamat",
      saveTimestamp: "Simpan cap masa",
      cancel: "Batal",
      closeTimestampOptions: "Tutup pilihan cap masa",
      segmentTextAria: "Teks segmen",
      // Minutes Preview
      meetingMinutesFallback: "Minit Mesyuarat",
      discussionsHeading: "Perkara Dibincangkan",
      decisionsHeading: "Keputusan Mesyuarat",
      actionItemsHeading: "Tindakan Susulan",
      colAction: "Tindakan",
      colOwner: "Pihak",
      colTarget: "Sasaran",
      pastRefTooltip: "Rujukan Lepas",
      pastRefHeaderBtn: "🔍 Rujukan Lepas",
      ragRefTitle: "Rujukan Mesyuarat Lepas (Nextcloud RAG)",
      ragRefSearchPlaceholder: "Ubah suai topik atau cari minit mesyuarat lepas...",
      ragRefSearchBtn: "Cari",
      ragRefSearching: "Mencari rujukan mesyuarat lepas...",
      ragRefEmpty: "Tiada rujukan lepas ditemui",
      ragRefOffline: "Servis RAG tidak aktif",
      ragRefOpenPdf: "Buka PDF",
      ragRefMatchLabel: "Padanan",
      ragRefQueryAria: "Cari rujukan mesyuarat lepas",
      ragSearchRailTooltip: "Carian Minit",
      ragSearchTitle: "Carian Arkib Pintar (RAG+)",
      ragSearchSubtitle: "Arkib Semantik Nextcloud Mengikut Jabatan",
      ragSearchPlaceholder: "Cari minit mesyuarat lepas, topik, keputusan, atau kata kunci...",
      ragSearchColdStart: "Memuatkan model embedding (permulaan sejuk mungkin mengambil masa sehingga 30 saat)...",
      ragSearchInitialHint: "Masukkan topik, keputusan, nama projek, atau kata kunci untuk mencari minit mesyuarat yang diarkibkan.",
      ragSearchResultsCount: "{count} dokumen sepadan",
      // Footer & Actions
      saveToNextcloud: "Simpan ke Nextcloud",
      saveToNextcloudTitle: "Simpan perubahan ke Nextcloud",
      saving: "Menyimpan...",
      downloadVtt: "Muat Turun VTT",
      unsavedChanges: "Belum disimpan",
      downloadPdf: "Muat Turun PDF",
      downloadDocx: "Muat Turun DOCX",
      openNewTab: "Buka Tab Baharu",
      reviewTranscript: "Semak Transkrip",
      // Status & Dialogs
      confirmSwitchUnsaved: "Anda mempunyai perubahan yang belum disimpan. Tukar transkrip tanpa menyimpan?",
      loadingTranscript: "Memuatkan transkrip...",
      failedLoadTranscript: "Gagal memuatkan transkrip: {error}",
      generatingMinutes: "Menjana Minit Mesyuarat...",
      savingToNextcloud: "Menyimpan perubahan ke Nextcloud...",
      savedToNextcloud: "Perubahan disimpan ke Nextcloud.",
      actionSucceeded: "Tindakan berjaya.",
      errorPrefix: "Ralat: {error}",
      // Chat Cards & Previews
      transcriptPreview: "Pratonton Transkrip",
      previewPdfTitle: "Pratonton PDF",
      previewBtn: "Pratonton",
      downloadBtn: "Muat Turun",
      // AI Queue Workspace
      aiQueue: "Giliran AI",
      concurrentTasks: "{count} tugasan serentak",
      liveBadge: "Langsung",
      glossaryTitle: "Kamus Istilah Syarikat",
      glossaryShort: "Kamus Istilah",
      glossarySubtitle: "Nama staf, klien, atau akronim rasmi untuk meningkatkan ketepatan transkrip dan minit.",
      glossaryPlaceholder: "Tambah istilah (pisah dengan koma untuk banyak)...",
      glossaryInputAria: "Tambah istilah kamus syarikat",
      glossaryTermsCount: "{count} istilah",
      glossaryEmpty: "Tiada istilah disimpan.",
      glossaryRemove: "Buang istilah",
      glossaryLoading: "Memuatkan...",
      glossaryLoadFailed: "Gagal memuatkan kamus istilah.",
      glossarySaved: "Disimpan",
      glossarySaveFailed: "Gagal menyimpan istilah.",
      addBtn: "Tambah",
      refreshQueueTitle: "Muat semula status giliran",
      refreshBtn: "Muat Semula",
      refreshingBtn: "Memuat semula...",
      backToChatTitle: "Kembali ke ruang sembang",
      backBtn: "Kembali",
      metricProcessing: "Sedang Diproses",
      metricQueued: "Dalam Giliran",
      metricRecent: "Baru Selesai",
      waitingCount: "{count} menunggu",
      tasksCount: "{count} tugasan",
      noActiveTask: "Tiada tugasan aktif",
      noQueuedTask: "Tiada giliran menunggu",
      cancelTask: "Batalkan tugasan",
      cancelQueuedTask: "Batalkan tugasan dalam giliran",
      filterRecentAria: "Tapis rekod terkini",
      filterAll: "Semua ({count})",
      filterCompleted: "Selesai ({count})",
      filterFailed: "Gagal ({count})",
      noCompletedRecords: "Tiada rekod selesai",
      noFailedRecords: "Tiada rekod gagal",
      noRecentRecords: "Tiada rekod terkini",
      statusCompleted: "Selesai",
      statusCancelled: "Dibatalkan",
      statusFailed: "Gagal",
      reviewBtn: "Semak",
      reviewTranscriptTitle: "Semak transkrip",
      downloadVttTitle: "Muat turun VTT",
      previewFileTitle: "Pratonton {filename}",
      downloadPdfTitle: "Muat turun PDF",
      downloadDocxTitle: "Muat turun DOCX",
      retryTaskTitle: "Cuba semula tugasan",
      retryBtn: "Cuba Semula",
      deleteRecordTitle: "Padam rekod",
      requestFailedHttp: "Permintaan gagal (HTTP {status})",
      queueServerUnreachable: "Gagal menghubungi pelayan giliran AI.",
      queueRefreshFailedHttp: "Gagal memuat semula status giliran (HTTP {status}).",
      almostDone: "Hampir selesai...",
      etaSec: "~{s}s lagi",
      etaMinSec: "~{m}m {s}s lagi",
      etaHourMin: "~{h}j {m}m lagi",
      defaultTaskType: "Tugasan AI",
      defaultStageTranscribing: "Mentranskrip",
      defaultStageWaiting: "Menunggu",
      defaultDocumentName: "dokumen",
      processingSteps: "Langkah pemprosesan",
      toggleProcessingSteps: "Togol langkah pemprosesan",
      inlineActionProcessMeetingRunning: "Menyediakan minit mesyuarat",
      inlineActionProcessMeetingDone: "Minit mesyuarat telah disediakan",
      inlineActionTranscribeVttRunning: "Mentranskripsi audio ke VTT",
      inlineActionTranscribeVttDone: "Audio telah ditranskripsi ke VTT",
      inlineActionListFilesRunning: "Menyemak fail mesyuarat yang dimuat naik",
      inlineActionListFilesDone: "Fail mesyuarat telah disemak",
      inlineActionKrisaDocRunning: "Menyediakan dokumen KRISA...",
      inlineActionKrisaDocDone: "Dokumen KRISA telah disediakan",
      // Live Pending Job Hydration
      pendingJobQueued: "Fail anda berada dalam giliran (#{pos}) dan akan diproses di latar belakang...",
      pendingJobProcessing: "Fail anda sedang diproses di latar belakang...",
      pendingJobAutoUpdateHint: "Mesej ini akan dikemas kini secara automatik sebaik sahaja selesai.",
      pendingJobFailed: "Pemprosesan latar belakang gagal: {error}",
      pendingJobCancelled: "Pemprosesan latar belakang telah dibatalkan.",
      pendingJobFileLabel: "Fail:",
      pendingJobDownloadVttLabel: "Muat Turun VTT:",
      pendingJobOpenCanvas: "Buka Canvas A2UI",
      pendingJobDurationLangSeg: "{duration}s, bahasa: {lang}, {count} segmen",
      pendingJobCancelHintBefore: "Ingin batalkan? Klik Batal atau urus dalam ",
      pendingJobCancelHintAfter: ".",
      pendingJobCancelling: "Membatalkan...",
      composerLockMessage:
        "Satu tugasan sedang diproses dalam chat ini. Tunggu sehingga selesai, batalkan di atas, atau mulakan Chat Baharu untuk fail lain.",
      composerLockNewChat: "Chat Baharu",
      composerLockViewQueue: "Lihat Giliran AI",
      // Quick-Fill 5W1H (Agent 2 Minutes Only)
      qfTitle: "Isian Pantas 5W1H",
      qfMissingBadge: "Perlu Diisi",
      qfDetectedBadge: "✓ Dikesan",
      qfFilterMissingOnly: "Medan Kosong Sahaja",
      qfFilterShowAll: "Papar Semua 5W1H",
      qfLabelWhat: "Apa / Tajuk",
      qfLabelWhenDate: "Bila / Tarikh",
      qfLabelWhenTime: "Bila / Masa",
      qfLabelWhere: "Di Mana / Tempat atau Platform",
      qfLabelWho: "Siapa / Pengerusi",
      qfActionItemsHeading: "Bahagian 4: Pihak / Sasaran Kosong",
      qfColWho: "Pihak Berkaitan",
      qfColWhen: "Sasaran",
      qfApplyBtn: "Guna & Jana Semula PDF/DOCX",
      qfApplyingBtn: "Menjana Semula...",
      qfResetBtn: "Set Semula",
      qfAllComplete: "Semua medan 5W1H telah lengkap.",
      qfSuccessNotice: "5W1H dikemas kini dan PDF/DOCX dijana semula.",
      templateLabel: "Templat",
      templateDefaultOption: "Format Rasmi SV / DBP (Lalai)",
      templateUploadBtn: "Muat Naik Templat (.docx)",
      templateUploading: "Memuat naik templat...",
      templateUploadSuccess: "Templat dimuat naik: {name}",
      templateUploadError: "Muat naik templat gagal: {error}",
      qfErrorNotice: "Gagal mengemas kini 5W1H: {error}",
      qfLivePreviewBadge: "Pratonton Langsung",
      qfMetaDateTime: "Tarikh / Masa",
      qfMetaVenue: "Tempat / Platform",
      qfMetaChair: "Pengerusi",
    },
  };

  function loadSavedLang() {
    try {
      const saved = window.localStorage.getItem(LANG_STORAGE_KEY);
      if (saved === "en" || saved === "bm") return saved;
    } catch {}
    return "en";
  }

  let currentLang = loadSavedLang();

  function t(key, vars) {
    const dict = translations[currentLang] || translations.en;
    let str = Object.prototype.hasOwnProperty.call(dict, key)
      ? dict[key]
      : (translations.en[key] ?? key);
    if (vars && typeof vars === "object") {
      Object.keys(vars).forEach((k) => {
        str = str.replace(new RegExp(`\\{${k}\\}`, "g"), String(vars[k] ?? ""));
      });
    }
    return str;
  }

  function localizeQueueStage(rawStage, fallbackKey) {
    const s = String(rawStage || "").trim();
    if (!s) return t(fallbackKey);
    if (currentLang === "en") {
      const low = s.toLowerCase();
      if (low === "mentranskrip") return "Transcribing";
      if (low === "menunggu") return "Waiting";
      if (low === "dibatalkan") return "Cancelled";
      if (low === "selesai") return "Completed";
      if (low === "gagal") return "Failed";
    }
    return s;
  }

  function createLangToggle() {
    const group = document.createElement("div");
    group.className = "plaud-lang-toggle";
    group.setAttribute("role", "group");
    group.setAttribute("aria-label", t("langSwitchAria"));

    ["en", "bm"].forEach((code) => {
      const btn = document.createElement("button");
      btn.type = "button";
      btn.className = `plaud-lang-btn${currentLang === code ? " active" : ""}`;
      btn.dataset.plaudLangOption = code;
      btn.setAttribute("aria-pressed", currentLang === code ? "true" : "false");
      btn.textContent = code.toUpperCase();
      btn.addEventListener("click", (e) => {
        e.preventDefault();
        e.stopPropagation();
        setUiLanguage(code);
      });
      group.appendChild(btn);
    });
    return group;
  }

  function syncAllLangToggles() {
    document.querySelectorAll(".plaud-lang-toggle").forEach((group) => {
      group.setAttribute("aria-label", t("langSwitchAria"));
      group.querySelectorAll(".plaud-lang-btn").forEach((btn) => {
        const isActive = btn.dataset.plaudLangOption === currentLang;
        btn.classList.toggle("active", isActive);
        btn.setAttribute("aria-pressed", isActive ? "true" : "false");
      });
    });
  }

  function setUiLanguage(nextLang) {
    const normalized = nextLang === "bm" ? "bm" : "en";
    if (normalized === currentLang) return;
    currentLang = normalized;
    try {
      window.localStorage.setItem(LANG_STORAGE_KEY, currentLang);
    } catch {}
    applyLanguageToAllViews();
    if (isRsiKamusOpen) renderRsiKamusDrawer();
    if (isRagRefOpen) renderRagRefPanel();
    if (typeof pendingJobPollers !== "undefined") {
      pendingJobPollers.forEach((entry, jobId) => {
        if (!entry || !entry.lastData || !entry.bindings) return;
        entry.bindings.forEach((boundCard, el) => {
          if (el.isConnected && boundCard.isConnected) {
            renderJobHydrationCard(el, boundCard, jobId, entry.lastData);
          }
        });
      });
    }
    if (typeof syncChatComposerLock === "function") {
      syncChatComposerLock();
    }
  }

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
    sparkle: svgIcon(`<path d="M12 3l1.9 5.1L19 10l-5.1 1.9L12 17l-1.9-5.1L5 10l5.1-1.9L12 3z"/>`),
  };

  let currentJobId = null;
  let currentSurface = null;
  let cuesState = [];
  // Phase 2 RSI state (fail-open; never blocks core VTT editor)
  let initialVttText = "";
  let preRsiCuesSnapshot = null;
  let rsiSummaryText = "";
  let rsiSuggestions = [];
  let rsiOfflineNotice = "";
  let isRsiNormalizing = false;
  let isRsiKamusOpen = false;
  let rsiKamusFilterStatus = "all";
  let rsiKamusFilterProfile = "all";
  let rsiKamusSearch = "";
  let rsiKamusStats = null;
  let rsiKamusRules = [];
  let rsiKamusGoldenSet = [];
  let rsiKamusTab = "rules";
  let rsiReplayConflictByRule = {};
  let rsiKamusLoading = false;
  let rsiKamusError = "";
  let rsiPendingDeleteKey = null;
  let rsiPendingDeleteTimer = null;
  let rsiDeletingKey = null;
  let rsiUndoState = null;
  let rsiUndoTimer = null;
  let rsiKamusKeydownBound = false;
  // Past Meeting References (Nextcloud RAG) side panel state
  let isRagRefOpen = false;
  let ragRefQuery = "";
  let ragRefExcludeOverride = "";
  let ragRefResults = [];
  let ragRefLoading = false;
  let ragRefAvailable = true;
  let ragRefSearched = false;
  let ragRefKeydownBound = false;
  let ragRefAbortController = null;
  let isOpen = false;
  let isBusy = false;
  let busyAction = null;
  let statusMsg = "";
  let statusI18n = null;
  let availableTemplates = [];
  let selectedTemplateId = "default";
  let templatesLoaded = false;
  let templateUploading = false;

  function syncSelectedTemplateFromSurface(surface) {
    if (!surface || typeof surface !== "object") return;
    const surfTplId = String(surface.template_id || surface.dataModel?.template_id || "").trim();
    if (surfTplId) {
      selectedTemplateId = surfTplId;
    }
  }

  async function loadDocumentTemplates(force = false) {
    if (templatesLoaded && !force) return;
    try {
      const headers = {};
      if (typeof window.__2enaiGetUserEmail === "function") {
        const em = window.__2enaiGetUserEmail();
        if (em) headers["X-2enAI-Email"] = em;
      }
      const resp = await fetch(`${API_BASE}/api/v1/templates`, { headers });
      const data = await resp.json().catch(() => ({}));
      if (resp.ok && Array.isArray(data.templates)) {
        availableTemplates = data.templates;
        templatesLoaded = true;
      }
    } catch (_err) {
      // Fail-open: keep default template option
    }
  }

  function createTemplateSelectorBar(onRefresh = null) {
    const refreshFn = typeof onRefresh === "function" ? onRefresh : renderPanelPreserveScroll;
    if (!templatesLoaded) {
      loadDocumentTemplates().then(() => {
        if (isOpen) refreshFn();
      });
    }
    const bar = document.createElement("div");
    bar.className = "a2ui-card";
    bar.dataset.plaudTemplateBar = "true";
    bar.style.cssText = "display:flex;align-items:center;flex-wrap:wrap;gap:8px;padding:8px 10px;margin-bottom:10px;";

    const lbl = document.createElement("label");
    lbl.style.cssText = "font-size:12px;font-weight:600;color:var(--plaud-text-muted);flex-shrink:0;";
    lbl.textContent = `${t("templateLabel")}:`;

    const sel = document.createElement("select");
    sel.style.cssText = "flex:1;min-width:160px;font-size:12px;padding:4px 8px;border-radius:6px;border:1px solid var(--plaud-border);background:var(--plaud-surface);color:var(--plaud-text);";
    const jinjaTemplates = availableTemplates.filter((tpl) => {
      const eng = String(tpl?.engine_type || "").toLowerCase();
      const tid = String(tpl?.id || "");
      return eng !== "krisa_mcp" && !tid.startsWith("krisa_") && !tpl?.is_builtin_krisa;
    });
    const list = jinjaTemplates.length > 0
      ? jinjaTemplates
      : [{ id: "default", name: t("templateDefaultOption"), is_default: true }];
    list.forEach((tpl) => {
      const opt = document.createElement("option");
      const tplId = String(tpl.id || "default");
      opt.value = tplId;
      opt.textContent = tplId === "default"
        ? t("templateDefaultOption")
        : (tpl.is_default ? `${String(tpl.name || tplId)} ★` : String(tpl.name || tplId));
      if (opt.value === selectedTemplateId) opt.selected = true;
      sel.appendChild(opt);
    });
    sel.onchange = () => {
      selectedTemplateId = sel.value || "default";
    };

    const fileInput = document.createElement("input");
    fileInput.type = "file";
    fileInput.accept = ".docx";
    fileInput.style.display = "none";

    const uploadBtn = document.createElement("button");
    uploadBtn.type = "button";
    uploadBtn.className = "a2ui-btn a2ui-btn-secondary";
    uploadBtn.style.cssText = "padding:4px 10px;font-size:12px;flex-shrink:0;";
    uploadBtn.disabled = templateUploading;
    uploadBtn.textContent = templateUploading ? t("templateUploading") : t("templateUploadBtn");
    uploadBtn.onclick = () => fileInput.click();

    fileInput.onchange = async () => {
      const file = fileInput.files && fileInput.files[0];
      fileInput.value = "";
      if (!file) return;
      templateUploading = true;
      refreshFn();
      try {
        const fd = new FormData();
        fd.append("file", file);
        const resp = await fetch(`${API_BASE}/api/v1/templates/upload`, {
          method: "POST",
          body: fd,
        });
        const data = await resp.json().catch(() => ({}));
        if (!resp.ok) throw new Error(data.detail || `HTTP ${resp.status}`);
        await loadDocumentTemplates(true);
        if (data.template && data.template.id) {
          selectedTemplateId = String(data.template.id);
        }
        statusI18n = { key: "templateUploadSuccess", vars: { name: String(data.template?.name || file.name) } };
        statusMsg = t("templateUploadSuccess", { name: String(data.template?.name || file.name) });
        statusType = "success";
        if (onRefresh) {
          pdfQfStatus = { type: "success", i18nKey: "templateUploadSuccess", vars: { name: String(data.template?.name || file.name) } };
        }
      } catch (err) {
        statusI18n = { key: "templateUploadError", vars: { error: err?.message || String(err) } };
        statusMsg = t("templateUploadError", { error: err?.message || String(err) });
        statusType = "error";
        if (onRefresh) {
          pdfQfStatus = { type: "error", i18nKey: "templateUploadError", vars: { error: err?.message || String(err) } };
        }
      } finally {
        templateUploading = false;
        refreshFn();
      }
    };

    bar.append(lbl, sel, uploadBtn, fileInput);
    return bar;
  }
  let statusType = "info";
  let audioEl = null;
  let activeCueId = null;
  let previewStopAt = null;
  let activeSampleSpeaker = null;
  let speakerUndoStack = [];
  let isProgrammaticSeek = false;
  let hasUnsavedChanges = false;
  let unsavedIndicatorEl = null;
  let isSpeakersOpen = window.innerWidth >= 640;
  let qfIsOpen = true;
  let qfShowAll = false;
  let qfApplying = false;
  let qfDraftJobId = null;
  let qfDraft = null;
  let isFindReplaceOpen = false;
  let findQuery = "";
  let replaceQuery = "";
  let findStatusMsg = "";
  let findStatusI18n = null;
  let lastDeletedSegment = null;
  let undoToastTimer = null;
  let pendingFocusCueId = null;
  let lastHighlightedCueIndex = -1;
  let cueItemEls = [];
  let canvasFlowHostEl = null;
  const seenJobIds = new Set();
  const collapsedFlowJobIds = new Set();
  const expandedRecentFlowJobIds = new Set();
  const lastActiveFlowStepByJob = new Map();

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
    .plaud-composer-locked {
      position: relative !important;
    }
    .plaud-composer-locked textarea,
    .plaud-composer-locked input,
    .plaud-composer-locked button,
    .plaud-composer-locked [contenteditable="true"] {
      pointer-events: none !important;
      opacity: 0.52 !important;
      cursor: not-allowed !important;
    }
    .plaud-composer-lock-banner {
      display: flex;
      flex-wrap: wrap;
      align-items: center;
      justify-content: space-between;
      gap: 10px;
      margin: 0 auto 8px;
      padding: 10px 14px;
      max-width: 768px;
      width: 100%;
      border-radius: 10px;
      border: 1px solid rgba(96, 165, 250, 0.35);
      background: rgba(30, 41, 59, 0.82);
      color: #e2e8f0;
      font-size: 13px;
      line-height: 1.45;
      box-sizing: border-box;
    }
    .plaud-composer-lock-actions {
      display: inline-flex;
      align-items: center;
      gap: 8px;
      flex-shrink: 0;
    }
    .plaud-composer-lock-btn {
      display: inline-flex;
      align-items: center;
      padding: 4px 10px;
      border-radius: 7px;
      border: 1px solid rgba(148, 163, 184, 0.38);
      background: rgba(51, 65, 85, 0.72);
      color: #f8fafc;
      font-size: 12px;
      font-weight: 500;
      cursor: pointer;
    }
    .plaud-composer-lock-btn:hover {
      background: rgba(71, 85, 105, 0.9);
    }
    .plaud-composer-lock-link {
      background: none;
      border: none;
      padding: 2px 4px;
      color: #93c5fd;
      text-decoration: underline;
      font-size: 12px;
      font-weight: 500;
      cursor: pointer;
    }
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
      width: calc(100vw - min(540px, 46vw)) !important;
      max-width: calc(100vw - min(540px, 46vw)) !important;
      transition: width 0.2s ease;
    }

    #plaud-a2ui-panel {
      position: fixed;
      top: 0;
      right: 0;
      width: min(540px, 46vw);
      max-width: 100vw;
      height: 100vh;
      background: var(--plaud-bg);
      color: var(--plaud-text);
      border-left: 1px solid var(--plaud-border);
      z-index: 40;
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
    .a2ui-header-actions {
      display: inline-flex;
      align-items: center;
      gap: 8px;
      flex-shrink: 0;
    }
    .plaud-lang-toggle {
      display: inline-flex;
      align-items: center;
      background: var(--plaud-bg);
      border: 1px solid var(--plaud-border);
      border-radius: 8px;
      padding: 2px;
      gap: 2px;
      flex-shrink: 0;
    }
    .plaud-lang-btn {
      background: transparent;
      color: var(--plaud-text-muted);
      border: 1px solid transparent;
      border-radius: 6px;
      padding: 3px 7px;
      font-size: 11px;
      font-weight: 600;
      letter-spacing: 0.02em;
      line-height: 1.2;
      cursor: pointer;
      transition: background 150ms ease, color 150ms ease, border-color 150ms ease;
    }
    .plaud-lang-btn:hover:not(.active) {
      color: var(--plaud-text);
      background: var(--plaud-btn-ghost-hover);
    }
    .plaud-lang-btn.active {
      background: var(--plaud-btn-primary-bg);
      color: var(--plaud-btn-primary-fg) !important;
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
      flex-wrap: nowrap;
      min-width: 0;
    }
    .a2ui-speaker-row .a2ui-input {
      min-width: 0;
      width: 100%;
    }
    .a2ui-speaker-row .a2ui-btn {
      flex-shrink: 0;
    }
    .a2ui-speaker-label {
      min-width: 84px;
      max-width: 168px;
      font-size: 12px;
      color: var(--plaud-text-muted);
      overflow: hidden;
      text-overflow: ellipsis;
      white-space: nowrap;
      flex-shrink: 0;
    }
    .a2ui-collapsible-head {
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 8px;
      width: 100%;
      background: transparent;
      border: none;
      padding: 0;
      color: var(--plaud-text);
      cursor: pointer;
      text-align: left;
    }
    .a2ui-collapsible-chevron {
      font-size: 11px;
      color: var(--plaud-text-muted);
      transition: transform 150ms ease;
    }
    .a2ui-undo-toast {
      position: sticky;
      bottom: 12px;
      margin: 0 14px 10px;
      padding: 10px 14px;
      border-radius: 10px;
      background: #1f2937;
      color: #f9fafb;
      border: 1px solid rgba(255, 255, 255, 0.14);
      box-shadow: 0 8px 24px rgba(0, 0, 0, 0.35);
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 12px;
      font-size: 13px;
      z-index: 30;
    }
    .a2ui-undo-btn {
      background: #3b82f6;
      color: #ffffff;
      border: none;
      border-radius: 6px;
      padding: 5px 12px;
      font-size: 12px;
      font-weight: 600;
      cursor: pointer;
      flex-shrink: 0;
    }
    .a2ui-undo-btn:hover {
      background: #2563eb;
    }
    .a2ui-cue.a2ui-cue-warn {
      border-color: rgba(245, 158, 11, 0.78) !important;
      box-shadow: inset 0 0 0 1px rgba(245, 158, 11, 0.28);
    }
    .a2ui-cue-warn-badge {
      display: inline-flex;
      align-items: center;
      gap: 5px;
      margin-top: 6px;
      padding: 3px 8px;
      border-radius: 6px;
      font-size: 11px;
      font-weight: 500;
      color: #f59e0b;
      background: rgba(245, 158, 11, 0.12);
      border: 1px solid rgba(245, 158, 11, 0.35);
    }
    @media (max-width: 640px) {
      .a2ui-speaker-row {
        flex-wrap: wrap;
        gap: 6px;
      }
      .a2ui-speaker-label {
        width: 100%;
        max-width: none;
      }
      .a2ui-speaker-row .a2ui-input {
        flex: 1 1 140px;
      }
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
    [data-plaud-action-kind] .shimmer-clip,
    [data-plaud-action-kind] .shimmer-copy {
      display: none !important;
    }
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
      flex-shrink: 1;
      max-width: 100%;
    }
    .plaud-vtt-file-left {
      min-width: 0;
      flex: 1 1 140px;
      display: flex;
      align-items: center;
      gap: 10px;
      overflow: hidden;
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
    body.plaud-a2ui-open #root main,
    body.plaud-a2ui-open #root main .message-render,
    body.plaud-a2ui-open #root main .markdown,
    body.plaud-a2ui-open #root main [class*="message-content"],
    body.plaud-a2ui-open #root main .plaud-doc-cards-wrap,
    body.plaud-a2ui-open #root main .plaud-vtt-file-card {
      min-width: 0 !important;
      max-width: 100% !important;
      box-sizing: border-box !important;
    }
    body.plaud-a2ui-open #root main .plaud-vtt-file-card {
      flex-wrap: wrap !important;
      overflow: hidden !important;
    }
    body.plaud-a2ui-open #root main .plaud-vtt-file-left {
      min-width: 0 !important;
      max-width: 100% !important;
      flex: 1 1 100% !important;
      overflow: hidden !important;
    }
    body.plaud-a2ui-open #root main .plaud-vtt-file-name {
      min-width: 0 !important;
      max-width: 100% !important;
    }
    body.plaud-a2ui-open #root main .plaud-vtt-file-actions {
      width: 100%;
      flex-wrap: wrap !important;
      justify-content: flex-start;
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
      background: #ffffff;
      display: block;
    }
    .a2ui-pdf-loading {
      flex: 1;
      display: flex;
      align-items: center;
      justify-content: center;
      color: var(--plaud-text-muted);
      font-size: 13px;
      border: 1px solid var(--plaud-border);
      border-radius: 8px;
      background: var(--plaud-surface);
    }

    /* Keep LibreChat error/status toasts below the header bar with safe z-index */
    .toast-root,
    [data-radix-toast-viewport],
    div[class*="toast-root"] {
      top: 64px !important;
      z-index: 10050 !important;
    }
    .plaud-toast-close-btn {
      margin-left: 10px;
      background: rgba(255, 255, 255, 0.18);
      border: none;
      color: inherit;
      border-radius: 4px;
      width: 22px;
      height: 22px;
      display: inline-flex;
      align-items: center;
      justify-content: center;
      cursor: pointer;
      font-size: 14px;
      line-height: 1;
      flex-shrink: 0;
    }
    .plaud-toast-close-btn:hover {
      background: rgba(255, 255, 255, 0.32);
    }

    /* Global AI Queue & RAG Search Far-Left Rail Buttons & Full-Workspace Views */
    button[data-plaud-queue-btn="true"],
    button[data-plaud-rag-search-btn="true"] {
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
    button[data-plaud-queue-btn="true"] svg,
    button[data-plaud-rag-search-btn="true"] svg {
      width: 18px;
      height: 18px;
    }
    button[data-plaud-queue-btn="true"]:hover,
    button[data-plaud-queue-btn="true"].active,
    button[data-plaud-rag-search-btn="true"]:hover,
    button[data-plaud-rag-search-btn="true"].active {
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

    #plaud-queue-panel,
    #plaud-rag-search-panel {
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
    #plaud-queue-panel.plaud-q-light,
    #plaud-rag-search-panel.plaud-q-light {
      background-color: #ffffff;
    }
    #plaud-queue-panel.open,
    #plaud-rag-search-panel.open {
      display: flex;
    }
    .plaud-rag-search-form {
      display: flex;
      gap: 10px;
      align-items: center;
      width: 100%;
    }
    .plaud-rag-search-input {
      flex: 1;
      min-width: 0;
      height: 42px;
      padding: 0 14px;
      border-radius: 10px;
      border: 1px solid var(--plaud-border);
      background: var(--plaud-surface-2, #212121);
      color: var(--plaud-text);
      font-size: 14px;
      outline: none;
      box-sizing: border-box;
    }
    .plaud-rag-search-input:focus {
      border-color: #6b7280;
    }
    .plaud-rag-search-meta {
      font-size: 12.5px;
      color: var(--plaud-text-muted);
    }
    .plaud-rag-search-results {
      display: flex;
      flex-direction: column;
      gap: 12px;
    }
    .plaud-rag-search-card {
      background: var(--plaud-surface-2, #212121);
      border: 1px solid var(--plaud-border);
      border-radius: 12px;
      padding: 16px 18px;
      display: flex;
      flex-direction: column;
      gap: 10px;
    }
    .plaud-rag-search-card-head {
      display: flex;
      align-items: flex-start;
      justify-content: space-between;
      gap: 12px;
    }
    .plaud-rag-search-filename {
      font-size: 14px;
      font-weight: 600;
      color: var(--plaud-text);
      word-break: break-word;
      line-height: 1.4;
    }
    .plaud-rag-search-badge {
      flex-shrink: 0;
      font-size: 11.5px;
      font-weight: 600;
      padding: 3px 9px;
      border-radius: 999px;
      background: rgba(34, 197, 94, 0.16);
      color: #4ade80;
      border: 1px solid rgba(34, 197, 94, 0.35);
    }
    #plaud-rag-search-panel.plaud-q-light .plaud-rag-search-badge {
      color: #15803d;
      background: rgba(34, 197, 94, 0.12);
    }
    .plaud-rag-search-snippet {
      margin: 0;
      font-size: 13px;
      line-height: 1.55;
      color: var(--plaud-text-muted);
      white-space: pre-wrap;
      word-break: break-word;
    }
    .plaud-rag-search-card-foot {
      display: flex;
      justify-content: flex-end;
    }
    .plaud-rag-search-state {
      background: var(--plaud-surface-2, #212121);
      border: 1px solid var(--plaud-border);
      border-radius: 12px;
      padding: 28px 20px;
      text-align: center;
      font-size: 13.5px;
      color: var(--plaud-text-muted);
      line-height: 1.5;
    }
    .plaud-rag-search-state.cold {
      border-color: rgba(59, 130, 246, 0.4);
      background: rgba(59, 130, 246, 0.08);
      color: var(--plaud-text);
    }
    .plaud-rag-search-state.offline {
      border-color: rgba(245, 158, 11, 0.45);
      background: rgba(245, 158, 11, 0.08);
      color: #fbbf24;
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

    /* Gemini-Style Processing Flow Drawer */
    .plaud-flow-drawer {
      margin-top: 6px;
      display: flex;
      flex-direction: column;
      gap: 6px;
    }
    .plaud-flow-drawer-canvas {
      margin: 0 0 12px 0;
      padding: 10px 12px;
      border-radius: 10px;
      background: var(--plaud-surface);
      border: 1px solid var(--plaud-border);
    }
    .plaud-inline-flow-host {
      display: block !important;
      position: relative !important;
      float: none !important;
      clear: both !important;
      width: 100% !important;
      height: auto !important;
      min-height: 0 !important;
      margin: 8px 0 14px 0 !important;
      box-sizing: border-box !important;
    }
    .plaud-flow-drawer-inline {
      position: relative;
      width: 100%;
      height: auto;
      margin-top: 0;
      padding: 8px 12px;
      border-radius: 10px;
      background: var(--plaud-surface);
      border: 1px solid var(--plaud-border);
      box-sizing: border-box;
    }
    .plaud-flow-toggle {
      align-self: flex-start;
      background: transparent;
      border: none;
      padding: 2px 4px;
      margin-left: -4px;
      border-radius: 6px;
      color: var(--plaud-text-muted);
      font-size: 12px;
      font-weight: 500;
      display: inline-flex;
      align-items: center;
      gap: 6px;
      cursor: pointer;
      transition: color 150ms ease, background 150ms ease;
    }
    .plaud-flow-toggle:hover {
      color: var(--plaud-text);
      background: var(--plaud-btn-ghost-hover);
    }
    .plaud-flow-sparkle {
      display: inline-flex;
      align-items: center;
      justify-content: center;
      color: var(--plaud-ts-end-fg);
      flex-shrink: 0;
    }
    .plaud-flow-sparkle.is-running svg {
      animation: plaudFlowSparklePulse 2s ease-in-out infinite;
    }
    @keyframes plaudFlowSparklePulse {
      0%, 100% { opacity: 0.7; transform: scale(0.95); }
      50% { opacity: 1; transform: scale(1.08); }
    }
    .plaud-flow-chevron {
      display: inline-flex;
      align-items: center;
      justify-content: center;
      transition: transform 160ms ease;
    }
    .plaud-flow-toggle[aria-expanded="false"] .plaud-flow-chevron {
      transform: rotate(-90deg);
    }
    .plaud-flow-list {
      margin-left: 6px;
      padding-left: 12px;
      border-left: 1.5px solid var(--plaud-border-strong);
      display: flex;
      flex-direction: column;
      gap: 5px;
    }
    .plaud-flow-list[hidden] {
      display: none;
    }
    .plaud-flow-step {
      font-size: 12px;
      line-height: 1.4;
      color: var(--plaud-text-muted);
      opacity: 0.72;
      transition: color 180ms ease, opacity 180ms ease;
      word-break: break-word;
    }
    .plaud-flow-step.is-active {
      color: var(--plaud-text);
      opacity: 1;
      font-weight: 500;
    }
    .plaud-flow-step.is-active.is-entering {
      animation: plaudFlowStepIn 220ms ease-out;
    }
    @keyframes plaudFlowStepIn {
      from { opacity: 0.25; transform: translateY(2px); }
      to { opacity: 1; transform: translateY(0); }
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
  let currentPdfFilename = "";
  let currentPdfBlobUrl = "";
  let pdfFetchAbortController = null;
  let pdfHeaderTitleEl = null;
  let pdfTemplateBarHostEl = null;
  let pdfHeaderSubEl = null;
  let pdfPastRefBtnEl = null;
  let pdfCloseBtnEl = null;
  let pdfBodyEl = null;
  let pdfQuickFillHostEl = null;
  let pdfIframeEl = null;
  let pdfDownloadLinkEl = null;
  let pdfDocxDownloadLinkEl = null;
  let pdfNewTabLinkEl = null;
  let pdfQfSurface = null;
  let pdfQfJobId = null;
  let pdfQfDraft = null;
  let pdfQfIsOpen = true;
  let pdfQfShowAll = false;
  let pdfQfApplying = false;
  let pdfQfStatus = null;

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

  function unmountPdfPreview() {
    if (pdfFetchAbortController) {
      try { pdfFetchAbortController.abort(); } catch {}
      pdfFetchAbortController = null;
    }
    if (pdfIframeEl) {
      try { pdfIframeEl.src = "about:blank"; } catch {}
      try { pdfIframeEl.remove(); } catch {}
      pdfIframeEl = null;
    }
    if (currentPdfBlobUrl) {
      try { URL.revokeObjectURL(currentPdfBlobUrl); } catch {}
      currentPdfBlobUrl = "";
    }
    currentPdfInlineUrl = "";
    currentPdfFilename = "";
    pdfHeaderTitleEl = null;
    pdfHeaderSubEl = null;
    pdfPastRefBtnEl = null;
    pdfCloseBtnEl = null;
    pdfBodyEl = null;
    pdfQuickFillHostEl = null;
    pdfDownloadLinkEl = null;
    pdfDocxDownloadLinkEl = null;
    pdfNewTabLinkEl = null;
    pdfQfSurface = null;
    pdfQfJobId = null;
    pdfQfDraft = null;
    pdfQfStatus = null;
    if (pdfView) {
      pdfView.textContent = "";
      pdfView.style.display = "none";
    }
  }

  let drawerOpenedLocationKey = "";
  let drawerRouteWatchTimer = null;

  function getCurrentLocationKey() {
    try {
      return `${window.location.pathname || ""}${window.location.search || ""}`;
    } catch {
      return "";
    }
  }

  function stopDrawerRouteWatch() {
    if (drawerRouteWatchTimer) {
      clearInterval(drawerRouteWatchTimer);
      drawerRouteWatchTimer = null;
    }
  }

  function checkDrawerRouteScope() {
    if (!isOpen || !drawerOpenedLocationKey) return;
    const nowKey = getCurrentLocationKey();
    if (nowKey && nowKey !== drawerOpenedLocationKey) {
      closePanel();
    }
  }

  function startDrawerRouteWatch() {
    drawerOpenedLocationKey = getCurrentLocationKey();
    stopDrawerRouteWatch();
    drawerRouteWatchTimer = setInterval(checkDrawerRouteScope, 250);
  }

  function closePanel() {
    isOpen = false;
    drawerOpenedLocationKey = "";
    stopDrawerRouteWatch();
    previewStopAt = null;
    if (audioEl && !audioEl.paused) {
      audioEl.pause();
    }
    if (typeof isRsiKamusOpen !== "undefined" && isRsiKamusOpen && typeof closeRsiKamusDrawer === "function") {
      closeRsiKamusDrawer();
    }
    if (typeof isRagRefOpen !== "undefined" && isRagRefOpen && typeof closeRagRefPanel === "function") {
      closeRagRefPanel();
    }
    clearLiveCueHighlight();
    unmountPdfPreview();
    document.body.classList.remove("plaud-a2ui-open");
  }

  window.__plaudCloseCanvasDrawer = closePanel;
  window.addEventListener("plaud:close-a2ui-drawer", () => {
    if (isOpen) closePanel();
  });
  window.addEventListener("popstate", checkDrawerRouteScope);
  window.addEventListener("hashchange", checkDrawerRouteScope);
  document.addEventListener(
    "click",
    (e) => {
      if (!isOpen) return;
      const target = e.target;
      if (!target || typeof target.closest !== "function") return;
      if (
        target.closest('[data-testid="convo-item"], [data-testid="new-chat-button"], nav a, aside a')
      ) {
        setTimeout(checkDrawerRouteScope, 0);
        setTimeout(checkDrawerRouteScope, 120);
      }
    },
    true
  );

  function renderPdfTemplateBar() {
    if (!pdfTemplateBarHostEl) return;
    try {
      pdfTemplateBarHostEl.textContent = "";
      const tplBar = createTemplateSelectorBar(renderPdfTemplateBar);
      tplBar.style.margin = "8px 12px 0 12px";
      pdfTemplateBarHostEl.appendChild(tplBar);
    } catch (err) {
      console.error("[A2UI TemplateBar]", err);
    }
  }

  function syncPdfPreviewLanguage() {
    if (pdfHeaderTitleEl) pdfHeaderTitleEl.textContent = t("pdfPreviewTitle");
    renderPdfTemplateBar();
    if (pdfPastRefBtnEl) {
      pdfPastRefBtnEl.textContent = t("pastRefHeaderBtn");
      pdfPastRefBtnEl.title = t("pastRefTooltip");
    }
    if (pdfCloseBtnEl) {
      pdfCloseBtnEl.title = t("closePanel");
      setButtonIconLabel(pdfCloseBtnEl, SVG.x, t("close"));
    }
    if (pdfIframeEl) pdfIframeEl.title = t("pdfPreviewTitle");
    if (pdfDownloadLinkEl) setButtonIconLabel(pdfDownloadLinkEl, SVG.download, t("downloadPdf"));
    if (pdfDocxDownloadLinkEl) setButtonIconLabel(pdfDocxDownloadLinkEl, SVG.download, t("downloadDocx"));
    if (pdfNewTabLinkEl) setButtonIconLabel(pdfNewTabLinkEl, SVG.externalLink, t("openNewTab"));
    if (pdfQfSurface && pdfQuickFillHostEl) renderPdfQuickFillPanel();
  }

  function isMissing5W1HValShared(v) {
    const s = String(v || "").trim().toLowerCase();
    if (!s) return true;
    if (s.includes("tidak dinyatakan")) return true;
    return (
      s === "segera / tbd" ||
      s === "tbd" ||
      s === "n/a" ||
      s === "-" ||
      s === "untuk pengesahan urus setia berdasarkan rekod kehadiran rasmi"
    );
  }

  function renderPdfQuickFillPanel() {
    if (!pdfQuickFillHostEl) return;
    if (!pdfQfSurface || pdfQfSurface.mode !== "minutes") {
      pdfQuickFillHostEl.textContent = "";
      pdfQuickFillHostEl.style.display = "none";
      return;
    }

    const dm = pdfQfSurface.dataModel || {};
    const m = pdfQfSurface.minutes_data || dm.minutes_data || dm.minutes || {};
    const meta = m.metadata && typeof m.metadata === "object" ? m.metadata : {};
    const rawActionList = Array.isArray(m.tindakan_susulan)
      ? m.tindakan_susulan
      : Array.isArray(m.action_items)
        ? m.action_items
        : [];

    if (!pdfQfDraft) {
      pdfQfDraft = {
        title: isMissing5W1HValShared(m.title) ? "" : String(m.title || ""),
        tarikh: isMissing5W1HValShared(m.tarikh) ? "" : String(m.tarikh || ""),
        masa: isMissing5W1HValShared(m.masa) ? "" : String(m.masa || ""),
        tempat: isMissing5W1HValShared(m.tempat || meta.tempat_platform)
          ? ""
          : String(m.tempat || meta.tempat_platform || ""),
        pengerusi: isMissing5W1HValShared(m.pengerusi) ? "" : String(m.pengerusi || ""),
        actionUpdates: rawActionList.map((a) => ({
          who: isMissing5W1HValShared(a?.pihak_berkaitan || a?.assignee)
            ? ""
            : String(a?.pihak_berkaitan || a?.assignee || ""),
          when: isMissing5W1HValShared(a?.sasaran_status || a?.deadline)
            ? ""
            : String(a?.sasaran_status || a?.deadline || ""),
        })),
      };
      const hasMissingMeta =
        isMissing5W1HValShared(m.title) ||
        isMissing5W1HValShared(m.tarikh) ||
        isMissing5W1HValShared(m.masa) ||
        isMissing5W1HValShared(m.tempat || meta.tempat_platform) ||
        isMissing5W1HValShared(m.pengerusi);
      const hasMissingAction = rawActionList.some(
        (a) =>
          isMissing5W1HValShared(a?.pihak_berkaitan || a?.assignee) ||
          isMissing5W1HValShared(a?.sasaran_status || a?.deadline)
      );
      pdfQfShowAll = !(hasMissingMeta || hasMissingAction);
    }

    pdfQuickFillHostEl.textContent = "";
    pdfQuickFillHostEl.style.display = "block";

    const card = document.createElement("div");
    card.className = "a2ui-card";
    card.dataset.plaudPdfQuickFill5w1h = "true";
    card.style.margin = "8px 12px";

    const headRow = document.createElement("div");
    headRow.style.cssText = "display:flex;align-items:center;gap:8px;flex-wrap:wrap;";

    const toggleBtn = document.createElement("button");
    toggleBtn.type = "button";
    toggleBtn.className = "a2ui-collapsible-head";
    toggleBtn.style.flex = "1";
    toggleBtn.setAttribute("aria-expanded", pdfQfIsOpen ? "true" : "false");
    const titleSpan = document.createElement("span");
    titleSpan.className = "a2ui-section-title";
    titleSpan.textContent = t("qfTitle");
    const chevron = document.createElement("span");
    chevron.className = "a2ui-collapsible-chevron";
    chevron.textContent = pdfQfIsOpen ? "▲" : "▼";
    toggleBtn.append(titleSpan, chevron);
    toggleBtn.onclick = () => {
      pdfQfIsOpen = !pdfQfIsOpen;
      renderPdfQuickFillPanel();
    };
    headRow.appendChild(toggleBtn);

    if (pdfQfIsOpen) {
      const filterBtn = document.createElement("button");
      filterBtn.type = "button";
      filterBtn.className = "a2ui-btn a2ui-btn-secondary";
      filterBtn.style.cssText = "padding:4px 8px;font-size:11.5px;";
      filterBtn.textContent = pdfQfShowAll ? t("qfFilterMissingOnly") : t("qfFilterShowAll");
      filterBtn.onclick = () => {
        pdfQfShowAll = !pdfQfShowAll;
        renderPdfQuickFillPanel();
      };
      headRow.appendChild(filterBtn);
    }
    card.appendChild(headRow);

    if (pdfQfStatus) {
      const stEl = document.createElement("div");
      stEl.className = `a2ui-status ${pdfQfStatus.type || "info"}`;
      stEl.style.marginTop = "6px";
      stEl.textContent = pdfQfStatus.i18nKey
        ? t(pdfQfStatus.i18nKey, pdfQfStatus.vars || {})
        : String(pdfQfStatus.text || "");
      card.appendChild(stEl);
    }

    if (pdfQfIsOpen) {
      // Live preview summary strip (strictly .textContent)
      const previewStrip = document.createElement("div");
      previewStrip.style.cssText =
        "margin-top:8px;padding:6px 8px;border-radius:6px;font-size:11.5px;background:var(--plaud-surface-2,rgba(127,127,127,0.08));display:flex;flex-direction:column;gap:2px;";
      const pvTitle = document.createElement("strong");
      pvTitle.style.color = "var(--plaud-text)";
      const pvMeta = document.createElement("span");
      pvMeta.style.color = "var(--plaud-text-muted)";
      previewStrip.append(pvTitle, pvMeta);

      const syncStrip = () => {
        const titleVal = String(pdfQfDraft.title || "").trim() || String(m.title || t("meetingMinutesFallback"));
        const dtParts = [String(pdfQfDraft.tarikh || "").trim(), String(pdfQfDraft.masa || "").trim()].filter(Boolean);
        const dtVal = dtParts.join(", ") || String(meta.tarikh_masa || "Tidak dinyatakan");
        const venueVal = String(pdfQfDraft.tempat || "").trim() || String(meta.tempat_platform || "Tidak dinyatakan");
        const chairVal = String(pdfQfDraft.pengerusi || "").trim() || String(meta.pengerusi_kehadiran || "Tidak dinyatakan");
        pvTitle.textContent = titleVal;
        pvMeta.textContent = `${dtVal} • ${venueVal} • ${chairVal}`;
      };
      syncStrip();
      card.appendChild(previewStrip);

      const fieldsSpec = [
        { key: "title", label: t("qfLabelWhat"), orig: m.title },
        { key: "tarikh", label: t("qfLabelWhenDate"), orig: m.tarikh },
        { key: "masa", label: t("qfLabelWhenTime"), orig: m.masa },
        { key: "tempat", label: t("qfLabelWhere"), orig: m.tempat || meta.tempat_platform },
        { key: "pengerusi", label: t("qfLabelWho"), orig: m.pengerusi },
      ];

      const grid = document.createElement("div");
      grid.style.cssText =
        "display:grid;grid-template-columns:repeat(auto-fit,minmax(180px,1fr));gap:8px;margin-top:8px;";
      let visibleFields = 0;

      fieldsSpec.forEach((spec) => {
        const origMissing = isMissing5W1HValShared(spec.orig);
        if (!pdfQfShowAll && !origMissing) return;
        visibleFields += 1;

        const wrap = document.createElement("div");
        wrap.style.cssText = "display:flex;flex-direction:column;gap:3px;";
        const lblRow = document.createElement("div");
        lblRow.style.cssText = "display:flex;align-items:center;justify-content:space-between;gap:4px;";
        const lbl = document.createElement("label");
        lbl.style.cssText = "font-size:11px;font-weight:600;color:var(--plaud-text);";
        lbl.textContent = spec.label;
        const badge = document.createElement("span");
        badge.style.cssText = origMissing
          ? "font-size:10px;padding:1px 5px;border-radius:999px;background:rgba(245,158,11,0.18);color:#d97706;font-weight:600;"
          : "font-size:10px;padding:1px 5px;border-radius:999px;background:rgba(16,185,129,0.15);color:#059669;font-weight:600;";
        badge.textContent = origMissing ? t("qfMissingBadge") : t("qfDetectedBadge");
        lblRow.append(lbl, badge);

        const inp = document.createElement("input");
        inp.type = "text";
        inp.className = "a2ui-input";
        inp.value = String(pdfQfDraft[spec.key] || "");
        inp.placeholder = spec.label;
        inp.disabled = pdfQfApplying;
        inp.addEventListener("input", () => {
          pdfQfDraft[spec.key] = inp.value;
          syncStrip();
        });
        wrap.append(lblRow, inp);
        grid.appendChild(wrap);
      });
      if (visibleFields > 0) card.appendChild(grid);

      const actionRows = rawActionList
        .map((a, idx) => ({
          idx,
          a,
          missingWho: isMissing5W1HValShared(a?.pihak_berkaitan || a?.assignee),
          missingWhen: isMissing5W1HValShared(a?.sasaran_status || a?.deadline),
        }))
        .filter((it) => pdfQfShowAll || it.missingWho || it.missingWhen);

      if (actionRows.length > 0) {
        const actHead = document.createElement("div");
        actHead.className = "a2ui-section-title";
        actHead.style.cssText = "margin-top:8px;font-size:11px;";
        actHead.textContent = t("qfActionItemsHeading");
        card.appendChild(actHead);

        actionRows.forEach(({ idx, a, missingWho, missingWhen }) => {
          const rowBox = document.createElement("div");
          rowBox.style.cssText =
            "margin-top:5px;padding:5px 7px;border:1px solid var(--plaud-border);border-radius:6px;display:flex;flex-direction:column;gap:4px;";
          const taskLbl = document.createElement("div");
          taskLbl.style.cssText = "font-size:11px;color:var(--plaud-text);font-weight:500;";
          taskLbl.textContent = `#${idx + 1} ${String(a?.tindakan || a?.task || "")}`;
          rowBox.appendChild(taskLbl);

          const inps = document.createElement("div");
          inps.style.cssText = "display:grid;grid-template-columns:1fr 1fr;gap:6px;";
          if (!pdfQfDraft.actionUpdates[idx]) pdfQfDraft.actionUpdates[idx] = { who: "", when: "" };

          const whoInp = document.createElement("input");
          whoInp.type = "text";
          whoInp.className = "a2ui-input";
          whoInp.placeholder = t("qfColWho");
          whoInp.value = String(pdfQfDraft.actionUpdates[idx].who || "");
          whoInp.disabled = pdfQfApplying;
          if (missingWho) whoInp.style.borderColor = "#d97706";
          whoInp.addEventListener("input", () => {
            pdfQfDraft.actionUpdates[idx].who = whoInp.value;
          });

          const whenInp = document.createElement("input");
          whenInp.type = "text";
          whenInp.className = "a2ui-input";
          whenInp.placeholder = t("qfColWhen");
          whenInp.value = String(pdfQfDraft.actionUpdates[idx].when || "");
          whenInp.disabled = pdfQfApplying;
          if (missingWhen) whenInp.style.borderColor = "#d97706";
          whenInp.addEventListener("input", () => {
            pdfQfDraft.actionUpdates[idx].when = whenInp.value;
          });

          inps.append(whoInp, whenInp);
          rowBox.appendChild(inps);
          card.appendChild(rowBox);
        });
      } else if (visibleFields === 0) {
        const okEl = document.createElement("div");
        okEl.style.cssText = "font-size:11.5px;color:#059669;margin-top:6px;";
        okEl.textContent = t("qfAllComplete");
        card.appendChild(okEl);
      }

      const btnRow = document.createElement("div");
      btnRow.style.cssText = "display:flex;align-items:center;gap:8px;margin-top:8px;flex-wrap:wrap;";

      const applyBtn = document.createElement("button");
      applyBtn.type = "button";
      applyBtn.className = "a2ui-btn a2ui-btn-primary";
      applyBtn.disabled = pdfQfApplying;
      applyBtn.textContent = pdfQfApplying ? t("qfApplyingBtn") : t("qfApplyBtn");
      applyBtn.onclick = async () => {
        if (pdfQfApplying || !pdfQfJobId) return;
        pdfQfApplying = true;
        pdfQfStatus = null;
        renderPdfQuickFillPanel();
        try {
          const actionUpdatesPayload = [];
          (pdfQfDraft.actionUpdates || []).forEach((u, idx) => {
            const who = String(u?.who || "").trim();
            const when = String(u?.when || "").trim();
            if (who || when) {
              const entry = { index: idx };
              if (who) entry.who = who;
              if (when) entry.when = when;
              actionUpdatesPayload.push(entry);
            }
          });
          const res = await fetch(`${API_BASE}/api/v1/canvas/${encodeURIComponent(pdfQfJobId)}/action`, {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({
              action: "apply_quick_fill_5w1h",
              template_id: selectedTemplateId || "default",
              fields: {
                title: String(pdfQfDraft.title || "").trim(),
                tarikh: String(pdfQfDraft.tarikh || "").trim(),
                masa: String(pdfQfDraft.masa || "").trim(),
                tempat: String(pdfQfDraft.tempat || "").trim(),
                pengerusi: String(pdfQfDraft.pengerusi || "").trim(),
              },
              action_item_updates: actionUpdatesPayload,
            }),
          });
          const data = await res.json();
          if (!res.ok) throw new Error(data?.detail || `HTTP ${res.status}`);
          if (data.surface) {
            pdfQfSurface = data.surface;
            if (currentJobId === pdfQfJobId) currentSurface = data.surface;
          }
          pdfQfDraft = null;
          pdfQfStatus = { type: "success", i18nKey: "qfSuccessNotice" };

          const safePdfUrl = sanitizeHttpUrl(data.pdf_download_url);
          if (safePdfUrl) {
            const newPdfUrlObj = new URL(safePdfUrl);
            newPdfUrlObj.searchParams.delete("inline");
            if (pdfDownloadLinkEl) pdfDownloadLinkEl.href = newPdfUrlObj.toString();
            const newInlineObj = new URL(safePdfUrl);
            newInlineObj.searchParams.set("inline", "1");
            newInlineObj.searchParams.set("v", String(Date.now()));
            const bustedInline = newInlineObj.toString();
            if (pdfNewTabLinkEl) pdfNewTabLinkEl.href = bustedInline;
            currentPdfInlineUrl = bustedInline;
            loadPdfIntoIframe(bustedInline);
          }
          const safeDocxUrl = sanitizeHttpUrl(data.docx_download_url);
          if (safeDocxUrl && pdfDocxDownloadLinkEl) {
            pdfDocxDownloadLinkEl.href = safeDocxUrl;
            pdfDocxDownloadLinkEl.style.display = "inline-flex";
          }
        } catch (err) {
          pdfQfStatus = { type: "error", i18nKey: "qfErrorNotice", vars: { error: err?.message || String(err) } };
        } finally {
          pdfQfApplying = false;
          renderPdfQuickFillPanel();
        }
      };

      const resetBtn = document.createElement("button");
      resetBtn.type = "button";
      resetBtn.className = "a2ui-btn a2ui-btn-secondary";
      resetBtn.disabled = pdfQfApplying;
      resetBtn.textContent = t("qfResetBtn");
      resetBtn.onclick = () => {
        pdfQfDraft = null;
        pdfQfStatus = null;
        renderPdfQuickFillPanel();
      };

      btnRow.append(applyBtn, resetBtn);
      card.appendChild(btnRow);
    }

    pdfQuickFillHostEl.appendChild(card);
  }

  async function resolveAndMountPdfQuickFill(pdfBasename) {
    if (!pdfBasename || !pdfQuickFillHostEl) return;
    pdfQfSurface = null;
    pdfQfJobId = null;
    pdfQfDraft = null;
    pdfQfStatus = null;
    pdfQuickFillHostEl.style.display = "none";
    if (pdfDocxDownloadLinkEl) pdfDocxDownloadLinkEl.style.display = "none";

    // 1. Reuse active surface if it already matches this minutes PDF
    const curDm = currentSurface?.dataModel || {};
    const curPdfUrl = String(currentSurface?.pdf_download_url || curDm.pdf_download_url || "");
    if (
      currentSurface?.mode === "minutes" &&
      (curDm.pdf_filename === pdfBasename || (curPdfUrl && curPdfUrl.includes(encodeURIComponent(pdfBasename))))
    ) {
      pdfQfSurface = currentSurface;
      pdfQfJobId = currentSurface.job_id || currentJobId;
      syncSelectedTemplateFromSurface(currentSurface);
      renderPdfTemplateBar();
      const safeDocx = sanitizeHttpUrl(currentSurface.docx_download_url || curDm.docx_download_url);
      if (safeDocx && pdfDocxDownloadLinkEl) {
        pdfDocxDownloadLinkEl.href = safeDocx;
        pdfDocxDownloadLinkEl.style.display = "inline-flex";
      }
      renderPdfQuickFillPanel();
      return;
    }

    // 2. Fallback lookup by PDF filename on ai-service
    try {
      const resp = await fetch(`${API_BASE}/api/v1/canvas/by-pdf/${encodeURIComponent(pdfBasename)}`);
      if (!resp.ok) return;
      const surface = await resp.json();
      if (!isOpen || activePanelView !== "pdf" || currentPdfFilename !== pdfBasename) return;
      if (surface?.mode === "minutes" && (surface.minutes_data || surface.dataModel?.minutes_data)) {
        pdfQfSurface = surface;
        pdfQfJobId = surface.job_id;
        syncSelectedTemplateFromSurface(surface);
        renderPdfTemplateBar();
        const safeDocx = sanitizeHttpUrl(surface.docx_download_url || surface.dataModel?.docx_download_url);
        if (safeDocx && pdfDocxDownloadLinkEl) {
          pdfDocxDownloadLinkEl.href = safeDocx;
          pdfDocxDownloadLinkEl.style.display = "inline-flex";
        }
        renderPdfQuickFillPanel();
      }
    } catch {
      // Non-minutes PDF or offline; keep Quick-Fill hidden
    }
  }

  function ensurePdfPreviewDom() {
    if (pdfBodyEl && pdfHeaderSubEl) return;
    pdfView.textContent = "";

    const header = document.createElement("div");
    header.className = "a2ui-header";
    header.style.flexShrink = "0";
    const headerText = document.createElement("div");
    headerText.className = "a2ui-header-text";
    pdfHeaderTitleEl = document.createElement("h3");
    pdfHeaderTitleEl.textContent = t("pdfPreviewTitle");
    const subEl = document.createElement("small");
    pdfHeaderSubEl = document.createElement("span");
    pdfHeaderSubEl.className = "a2ui-header-filename";
    subEl.appendChild(pdfHeaderSubEl);
    headerText.append(pdfHeaderTitleEl, subEl);
    header.appendChild(headerText);

    const headerActions = document.createElement("div");
    headerActions.className = "a2ui-header-actions";

    const kamusBtn = document.createElement("button");
    kamusBtn.type = "button";
    kamusBtn.className = "a2ui-btn a2ui-btn-secondary";
    kamusBtn.style.padding = "5px 10px";
    kamusBtn.style.fontSize = "12px";
    kamusBtn.textContent = t("rsiKamusBtn");
    kamusBtn.onclick = () => openRsiKamusDrawer();
    headerActions.appendChild(kamusBtn);

    pdfPastRefBtnEl = document.createElement("button");
    pdfPastRefBtnEl.type = "button";
    pdfPastRefBtnEl.className = "a2ui-btn a2ui-btn-secondary";
    pdfPastRefBtnEl.style.padding = "5px 10px";
    pdfPastRefBtnEl.style.fontSize = "12px";
    pdfPastRefBtnEl.textContent = t("pastRefHeaderBtn");
    pdfPastRefBtnEl.title = t("pastRefTooltip");
    pdfPastRefBtnEl.onclick = () => {
      const excludeName = currentPdfFilename || getCurrentCanvasExcludeFilename();
      const dm = currentSurface?.dataModel || {};
      const dmPdf = String(dm.pdf_download_url || "");
      const matchesCurrentSurface = Boolean(excludeName && dmPdf && dmPdf.includes(encodeURIComponent(excludeName)));
      const seedQuery =
        (matchesCurrentSurface ? String(dm.minutes?.title || "").trim() : "") ||
        cleanMeetingQueryFromFilename(excludeName);
      openRagRefPanel(seedQuery, excludeName);
    };
    headerActions.appendChild(pdfPastRefBtnEl);

    headerActions.appendChild(createLangToggle());

    pdfCloseBtnEl = document.createElement("button");
    pdfCloseBtnEl.type = "button";
    pdfCloseBtnEl.className = "a2ui-close-btn";
    pdfCloseBtnEl.style.flexShrink = "0";
    pdfCloseBtnEl.title = t("closePanel");
    setButtonIconLabel(pdfCloseBtnEl, SVG.x, t("close"));
    pdfCloseBtnEl.onclick = closePanel;
    headerActions.appendChild(pdfCloseBtnEl);
    header.appendChild(headerActions);

    pdfTemplateBarHostEl = document.createElement("div");
    pdfTemplateBarHostEl.style.cssText = "flex-shrink:0;";
    renderPdfTemplateBar();

    pdfQuickFillHostEl = document.createElement("div");
    pdfQuickFillHostEl.style.cssText = "flex-shrink:0;max-height:42vh;overflow-y:auto;display:none;";

    pdfBodyEl = document.createElement("div");
    pdfBodyEl.className = "a2ui-pdf-body";

    const footer = document.createElement("div");
    footer.className = "a2ui-footer";

    pdfDownloadLinkEl = document.createElement("a");
    pdfDownloadLinkEl.className = "a2ui-btn a2ui-btn-secondary";
    pdfDownloadLinkEl.rel = "noopener noreferrer";
    setButtonIconLabel(pdfDownloadLinkEl, SVG.download, t("downloadPdf"));

    pdfDocxDownloadLinkEl = document.createElement("a");
    pdfDocxDownloadLinkEl.className = "a2ui-btn a2ui-btn-secondary";
    pdfDocxDownloadLinkEl.target = "_blank";
    pdfDocxDownloadLinkEl.rel = "noopener noreferrer";
    pdfDocxDownloadLinkEl.style.display = "none";
    setButtonIconLabel(pdfDocxDownloadLinkEl, SVG.download, t("downloadDocx"));

    pdfNewTabLinkEl = document.createElement("a");
    pdfNewTabLinkEl.className = "a2ui-btn a2ui-btn-ghost";
    pdfNewTabLinkEl.target = "_blank";
    pdfNewTabLinkEl.rel = "noopener noreferrer";
    setButtonIconLabel(pdfNewTabLinkEl, SVG.externalLink, t("openNewTab"));

    footer.append(pdfDownloadLinkEl, pdfDocxDownloadLinkEl, pdfNewTabLinkEl);
    pdfView.append(header, pdfTemplateBarHostEl, pdfQuickFillHostEl, pdfBodyEl, footer);
  }

  async function loadPdfIntoIframe(inlineUrl) {
    if (!pdfBodyEl) return;
    if (pdfFetchAbortController) {
      try { pdfFetchAbortController.abort(); } catch {}
    }
    const controller = new AbortController();
    pdfFetchAbortController = controller;

    if (pdfIframeEl) {
      try { pdfIframeEl.src = "about:blank"; } catch {}
      try { pdfIframeEl.remove(); } catch {}
      pdfIframeEl = null;
    }
    if (currentPdfBlobUrl) {
      try { URL.revokeObjectURL(currentPdfBlobUrl); } catch {}
      currentPdfBlobUrl = "";
    }

    pdfBodyEl.textContent = "";
    const loadingEl = document.createElement("div");
    loadingEl.className = "a2ui-pdf-loading";
    loadingEl.textContent = currentLang === "ms" ? "Memuatkan pratonton PDF..." : "Loading PDF preview...";
    pdfBodyEl.appendChild(loadingEl);

    let frameSrc = inlineUrl;
    try {
      const resp = await fetch(inlineUrl, { signal: controller.signal, credentials: "omit" });
      if (!resp.ok) throw new Error(`HTTP ${resp.status}`);
      const buf = await resp.arrayBuffer();
      if (controller.signal.aborted || !isOpen || activePanelView !== "pdf") return;
      const blob = new Blob([buf], { type: "application/pdf" });
      currentPdfBlobUrl = URL.createObjectURL(blob);
      frameSrc = `${currentPdfBlobUrl}#toolbar=1&view=FitH`;
    } catch (err) {
      if (controller.signal.aborted || !isOpen || activePanelView !== "pdf") return;
      // Fallback to direct inline URL if blob fetch fails
      frameSrc = inlineUrl;
    }

    if (controller.signal.aborted || !isOpen || activePanelView !== "pdf" || !pdfBodyEl) return;
    pdfBodyEl.textContent = "";
    pdfIframeEl = document.createElement("iframe");
    pdfIframeEl.className = "a2ui-pdf-iframe";
    pdfIframeEl.title = t("pdfPreviewTitle");
    pdfIframeEl.src = frameSrc;
    pdfBodyEl.appendChild(pdfIframeEl);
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
    const urlBasename = decodeURIComponent((parsedUrl.pathname || "").split("/").pop() || "").trim();
    const fullName = String(rawFilename || urlBasename || "minit_mesyuarat.pdf").trim();
    currentPdfFilename = urlBasename || fullName;
    const displayName = stripUuidPrefix(fullName) || fullName;
    pdfHeaderSubEl.title = fullName;
    pdfHeaderSubEl.textContent = displayName;

    pdfDownloadLinkEl.href = downloadUrl;
    pdfDownloadLinkEl.setAttribute("download", fullName);
    pdfNewTabLinkEl.href = inlineUrl;

    activePanelView = "pdf";
    vttView.style.display = "none";
    pdfView.style.display = "flex";
    isOpen = true;
    document.body.classList.add("plaud-a2ui-open");
    startDrawerRouteWatch();

    if (currentPdfInlineUrl !== inlineUrl || !pdfIframeEl) {
      currentPdfInlineUrl = inlineUrl;
      loadPdfIntoIframe(inlineUrl);
    }
    const isKrisaPdf = (parsedUrl.pathname || "").toLowerCase().includes("/api/v1/krisa/files/");
    if (isKrisaPdf) {
      if (pdfDocxDownloadLinkEl) {
        const siblingDocxUrl = downloadUrl.replace(/\.pdf$/i, ".docx");
        pdfDocxDownloadLinkEl.href = siblingDocxUrl;
        pdfDocxDownloadLinkEl.setAttribute("download", fullName.replace(/\.pdf$/i, ".docx"));
        pdfDocxDownloadLinkEl.style.display = "inline-flex";
      }
      if (pdfQuickFillMountEl) {
        pdfQuickFillMountEl.textContent = "";
        pdfQuickFillMountEl.style.display = "none";
      }
    } else {
      resolveAndMountPdfQuickFill(currentPdfFilename);
    }
  }

  async function openCanvas(jobId, opts = {}) {
    if (!jobId) return;
    unmountPdfPreview();
    if (currentJobId === jobId && currentSurface) {
      activePanelView = "vtt";
      pdfView.style.display = "none";
      vttView.style.display = "flex";
      isOpen = true;
      document.body.classList.add("plaud-a2ui-open");
      startDrawerRouteWatch();
      if (typeof activeWaveRedrawFn === "function") {
        requestAnimationFrame(activeWaveRedrawFn);
      }
      return;
    }
    if (currentJobId && currentJobId !== jobId && hasUnsavedChanges) {
      if (opts && opts.auto) {
        return;
      }
      const confirmSwitch = window.confirm(t("confirmSwitchUnsaved"));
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
    statusMsg = t("loadingTranscript");
    statusType = "info";
    document.body.classList.add("plaud-a2ui-open");
    startDrawerRouteWatch();
    renderPanel();
    try {
      const resp = await fetch(`${API_BASE}/api/v1/canvas/${encodeURIComponent(jobId)}/surface`);
      if (!resp.ok) throw new Error(`HTTP ${resp.status}`);
      currentSurface = await resp.json();
      syncSelectedTemplateFromSurface(currentSurface);
      cuesState = JSON.parse(JSON.stringify(currentSurface.dataModel?.cues || []));
      initialVttText = cuesToVtt(cuesState);
      preRsiCuesSnapshot = null;
      rsiSummaryText = "";
      rsiSuggestions = [];
      rsiOfflineNotice = "";
      setUnsavedChanges(false);
      statusMsg = "";
      renderPanel();
    } catch (err) {
      statusMsg = t("failedLoadTranscript", { error: err.message });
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

  function sanitizeSpeakerName(raw, maxLen = 80) {
    let cleaned = String(raw || "")
      .replace(/[:<>\r\n]+/g, " ")
      .replace(/\s+/g, " ")
      .trim();
    if (maxLen > 0 && cleaned.length > maxLen) {
      cleaned = cleaned.slice(0, maxLen).trim();
    }
    return cleaned;
  }

  function formatSpeakerWithRole(rawName, roleLabel) {
    const cleanName = sanitizeSpeakerName(rawName);
    const cleanRole = sanitizeSpeakerName(roleLabel, 32);
    if (!cleanName) return "";
    if (!cleanRole) return cleanName;
    if (/\([^)]*\)\s*$/.test(cleanName)) return cleanName;
    return sanitizeSpeakerName(`${cleanName} (${cleanRole})`);
  }

  function renderPanelPreserveScroll() {
    const scrollEl = panel ? panel.querySelector(".a2ui-body") : null;
    const prevTop = scrollEl ? scrollEl.scrollTop : 0;
    renderPanel();
    const nextScrollEl = panel ? panel.querySelector(".a2ui-body") : null;
    if (nextScrollEl) {
      nextScrollEl.scrollTop = prevTop;
    }
  }

  function pickSampleCueForSpeaker(spk) {
    const matches = (cuesState || []).filter(
      (c) => String(c?.speaker || "").trim() === spk && String(c?.text || "").trim().length > 0
    );
    if (matches.length === 0) return null;
    const clearCue = matches.find((c) => (Number(c.end) || 0) - (Number(c.start) || 0) >= 1.5);
    return clearCue || matches[0];
  }

  function updateSampleButtonsDom() {
    if (!panel) return;
    panel.querySelectorAll(".a2ui-sample-btn").forEach((btn) => {
      const spk = btn.dataset.speaker || "";
      const isPlaying = activeSampleSpeaker === spk && audioEl && !audioEl.paused;
      btn.textContent = isPlaying ? `■ ${t("speakerStopSample")}` : `▶ ${t("speakerPlaySample")}`;
      btn.classList.toggle("active", Boolean(isPlaying));
    });
  }

  function toggleSpeakerSample(spk) {
    if (!audioEl) return;
    if (activeSampleSpeaker === spk && !audioEl.paused) {
      previewStopAt = null;
      activeSampleSpeaker = null;
      audioEl.pause();
      updateSampleButtonsDom();
      return;
    }
    const sampleCue = pickSampleCueForSpeaker(spk);
    if (!sampleCue) return;
    const start = Math.max(0, Number(sampleCue.start) || 0);
    const end = Math.max(start + 0.5, Number(sampleCue.end) || start + 3.0);
    const stopAt = Math.min(end, start + 5.0);
    activeSampleSpeaker = spk;
    playFrom(start, sampleCue.id, stopAt);
    updateSampleButtonsDom();
  }

  function bulkRenameSpeaker(oldName, rawNewName, roleLabel = "") {
    const newName = formatSpeakerWithRole(rawNewName, roleLabel);
    if (!newName || newName === oldName) return false;
    const existingSpeakers = new Set(
      (cuesState || []).map((c) => String(c?.speaker || "").trim()).filter(Boolean)
    );
    const isMerge = existingSpeakers.has(newName);
    let updatedCount = 0;
    speakerUndoStack.push(JSON.parse(JSON.stringify(cuesState)));
    if (speakerUndoStack.length > 20) speakerUndoStack.shift();
    cuesState = cuesState.map((c) => {
      if (String(c?.speaker || "").trim() === oldName) {
        updatedCount += 1;
        return { ...c, speaker: newName };
      }
      return c;
    });
    if (activeSampleSpeaker === oldName) activeSampleSpeaker = newName;
    setUnsavedChanges(true);
    const noticeKey = isMerge ? "speakerMergedNotice" : "speakerRenamedNotice";
    statusI18n = { key: noticeKey, vars: { oldName, newName, count: updatedCount } };
    statusMsg = t(noticeKey, { oldName, newName, count: updatedCount });
    statusType = "info";
    renderPanelPreserveScroll();
    return true;
  }

  function undoSpeakerRename() {
    if (speakerUndoStack.length === 0) return;
    const snapshot = speakerUndoStack.pop();
    cuesState = JSON.parse(JSON.stringify(snapshot));
    setUnsavedChanges(true);
    statusI18n = { key: "speakerUndoneNotice", vars: {} };
    statusMsg = t("speakerUndoneNotice");
    statusType = "info";
    renderPanelPreserveScroll();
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
      const speaker = sanitizeSpeakerName(c.speaker || "");
      const text = String(c.text || "").trim();
      const cueLine = speaker && !text.startsWith(`${speaker}:`) ? `${speaker}: ${text}` : text;
      lines.push(`${fmtVttTs(start)} --> ${fmtVttTs(end)}`);
      lines.push(cueLine);
      lines.push("");
    }
    return lines.join("\n").replace(/\s+$/, "") + "\n";
  }

  function cuesToVttTextOnly(cues) {
    const lines = ["WEBVTT", ""];
    const sorted = (cues || [])
      .filter((c) => String(c?.text || "").trim().length > 0)
      .slice()
      .sort((a, b) => (Number(a?.start) || 0) - (Number(b?.start) || 0));
    for (const c of sorted) {
      const start = Number(c.start) || 0;
      const end = Math.max(start, Number(c.end ?? start) || start);
      const text = String(c.text || "").trim();
      lines.push(`${fmtVttTs(start)} --> ${fmtVttTs(end)}`);
      lines.push(text);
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
      ? t("generatingMinutes")
      : t("savingToNextcloud");
    statusType = "info";
    renderPanel();
    if (actionName === "generate_minutes") {
      fetchQueueStatus();
      scheduleQueuePoll();
    }
    try {
      const payloadBody = { action: actionName, cues: cuesState, ...extra };
      if (actionName === "generate_minutes" && selectedTemplateId) {
        payloadBody.template_id = selectedTemplateId;
      }
      const resp = await fetch(`${API_BASE}/api/v1/canvas/${encodeURIComponent(currentJobId)}/action`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payloadBody),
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
        const savedVttText = cuesToVtt(cuesState);
        if (initialVttText && savedVttText !== initialVttText) {
          const docId = currentJobId || currentSurface?.dataModel?.vtt_filename || null;
          rsiAutoLearnOnSave(initialVttText, savedVttText, docId);
        }
        initialVttText = savedVttText;
        setUnsavedChanges(false);
        statusI18n = { key: "savedToNextcloud", vars: {} };
        statusMsg = t("savedToNextcloud");
      } else {
        statusI18n = null;
        statusMsg = data.message || t("actionSucceeded");
      }
      statusType = "success";
    } catch (err) {
      statusI18n = null;
      statusMsg = t("errorPrefix", { error: err.message });
      statusType = "error";
    } finally {
      isBusy = false;
      busyAction = null;
      renderPanel();
      if (actionName === "generate_minutes") {
        fetchQueueStatus();
        scheduleQueuePoll();
      }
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

  function refreshAudioWaveformLabels() {
    if (!cachedAudioPinnedEl) return;
    const lbl = cachedAudioPinnedEl.querySelector(".a2ui-audio-label");
    if (lbl) lbl.textContent = t("originalRecording");
    const cv = cachedAudioPinnedEl.querySelector(".plaud-wave-canvas");
    if (cv) cv.setAttribute("aria-label", t("waveformAria"));
    const pBtn = cachedAudioPinnedEl.querySelector(".plaud-wave-play-btn");
    if (pBtn) {
      pBtn.title = t("playPause");
      pBtn.setAttribute("aria-label", t("playPause"));
    }
    const sBtn = cachedAudioPinnedEl.querySelector(".plaud-wave-speed-btn");
    if (sBtn) {
      sBtn.title = t("playbackSpeed");
      sBtn.setAttribute("aria-label", t("playbackSpeed"));
    }
    const mBtn = cachedAudioPinnedEl.querySelector(".plaud-wave-mute-btn");
    if (mBtn) {
      const isMuted = Boolean(audioEl && (audioEl.muted || audioEl.volume === 0));
      const mText = isMuted ? t("unmute") : t("mute");
      mBtn.title = mText;
      mBtn.setAttribute("aria-label", mText);
    }
  }

  function mountOrReuseAudioWaveformSection(rawAudioUrl) {
    let resolvedUrl = String(rawAudioUrl || "").trim();
    try {
      resolvedUrl = new URL(resolvedUrl, API_BASE).toString();
    } catch {
      // Keep raw URL if relative resolution fails
    }

    if (cachedAudioPinnedEl && cachedAudioPinnedUrl === resolvedUrl && audioEl) {
      refreshAudioWaveformLabels();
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
    audioLabel.textContent = t("originalRecording");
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
          activeSampleSpeaker = null;
          audio.pause();
          updateSampleButtonsDom();
        }
        syncLiveCueHighlight(audio);
      });
      audio.addEventListener("pause", () => {
        previewStopAt = null;
        activeSampleSpeaker = null;
        updateSampleButtonsDom();
      });
      audio.addEventListener("ended", () => {
        previewStopAt = null;
        activeSampleSpeaker = null;
        updateSampleButtonsDom();
        clearLiveCueHighlight();
      });
      audio.addEventListener("seeking", () => {
        if (!isProgrammaticSeek) {
          previewStopAt = null;
          activeSampleSpeaker = null;
          updateSampleButtonsDom();
        }
        syncLiveCueHighlight(audio);
      });
    }

    const wavePlayer = document.createElement("div");
    wavePlayer.className = "plaud-wave-player";

    const canvas = document.createElement("canvas");
    canvas.className = "plaud-wave-canvas";
    canvas.setAttribute("aria-label", t("waveformAria"));

    const controlsRow = document.createElement("div");
    controlsRow.className = "plaud-wave-controls";

    const playBtn = document.createElement("button");
    playBtn.type = "button";
    playBtn.className = "plaud-wave-play-btn";
    playBtn.title = t("playPause");
    playBtn.setAttribute("aria-label", t("playPause"));
    playBtn.innerHTML = SVG.play;

    const timeEl = document.createElement("span");
    timeEl.className = "plaud-wave-time";
    timeEl.textContent = "00:00 / 00:00";

    const rightControls = document.createElement("div");
    rightControls.className = "plaud-wave-right";

    const speedBtn = document.createElement("button");
    speedBtn.type = "button";
    speedBtn.className = "plaud-wave-speed-btn";
    speedBtn.title = t("playbackSpeed");
    speedBtn.setAttribute("aria-label", t("playbackSpeed"));
    speedBtn.textContent = "1x";

    const muteBtn = document.createElement("button");
    muteBtn.type = "button";
    muteBtn.className = "a2ui-icon-btn plaud-wave-mute-btn";
    muteBtn.title = t("mute");
    muteBtn.setAttribute("aria-label", t("mute"));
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
      const syncChatSummaryDuration = (realDurSec) => {
        if (!Number.isFinite(realDurSec) || realDurSec <= 0) return;
        const mins = Math.floor(realDurSec / 60);
        const secs = Math.floor(realDurSec % 60);
        const mmss = `${String(mins).padStart(2, "0")}:${String(secs).padStart(2, "0")}`;
        const durLabel = `${mmss} (${realDurSec.toFixed(1)}s)`;
        const vttName = String(currentSurface?.dataModel?.vtt_filename || "").trim();
        const walker = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
        let n;
        while ((n = walker.nextNode())) {
          const val = n.nodeValue || "";
          if (!val || val.length > 300) continue;
          if (n.parentElement && n.parentElement.closest("#plaud-a2ui-panel, #plaud-queue-panel")) continue;
          if (vttName && val.includes(vttName) && /\(\d+(?:\.\d+)?s,\s*bahasa:/i.test(val)) {
            n.nodeValue = val.replace(/\(\d+(?:\.\d+)?s,(\s*bahasa:)/i, `(${durLabel},$1`);
          }
        }
      };
      audio.addEventListener("loadedmetadata", () => {
        if (audio.playbackRate !== currentWaveSpeed) {
          audio.playbackRate = currentWaveSpeed;
        }
        syncChatSummaryDuration(audio.duration);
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
    const headerTitle = mode === "vtt" ? t("editorTitle") : t("minutesPreviewTitle");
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
      segSpan.textContent = t("segmentsCount", { count: cuesState.length });
      subEl.append(fileSpan, dotSpan, segSpan);
      headerText.appendChild(subEl);
    }
    header.appendChild(headerText);

    const headerActions = document.createElement("div");
    headerActions.className = "a2ui-header-actions";

    const kamusBtn = document.createElement("button");
    kamusBtn.type = "button";
    kamusBtn.className = "a2ui-btn a2ui-btn-secondary";
    kamusBtn.style.padding = "5px 10px";
    kamusBtn.style.fontSize = "12px";
    kamusBtn.textContent = t("rsiKamusBtn");
    kamusBtn.onclick = () => openRsiKamusDrawer();
    headerActions.appendChild(kamusBtn);

    const pastRefBtn = document.createElement("button");
    pastRefBtn.type = "button";
    pastRefBtn.className = "a2ui-btn a2ui-btn-secondary";
    pastRefBtn.style.padding = "5px 10px";
    pastRefBtn.style.fontSize = "12px";
    pastRefBtn.textContent = t("pastRefHeaderBtn");
    pastRefBtn.title = t("pastRefTooltip");
    pastRefBtn.onclick = () => {
      const excludeName = getCurrentCanvasExcludeFilename();
      const seedQuery =
        String(dm.minutes?.title || "").trim() ||
        cleanMeetingQueryFromFilename(displayFilename || fullFilename || excludeName);
      openRagRefPanel(seedQuery, excludeName);
    };
    headerActions.appendChild(pastRefBtn);

    headerActions.appendChild(createLangToggle());

    const closeBtn = document.createElement("button");
    closeBtn.type = "button";
    closeBtn.className = "a2ui-close-btn";
    closeBtn.style.flexShrink = "0";
    closeBtn.title = t("closePanel");
    setButtonIconLabel(closeBtn, SVG.x, t("close"));
    closeBtn.onclick = closePanel;
    headerActions.appendChild(closeBtn);
    header.appendChild(headerActions);
    vttView.appendChild(header);

    if (dm.audio_url) {
      const audioPinned = mountOrReuseAudioWaveformSection(dm.audio_url);
      vttView.appendChild(audioPinned);
    } else {
      teardownWaveformSection();
    }

    const body = document.createElement("div");
    body.className = "a2ui-body";

    const resolvedStatusText = statusI18n ? t(statusI18n.key, statusI18n.vars) : statusMsg;
    if (resolvedStatusText) {
      const st = document.createElement("div");
      st.className = `a2ui-status ${statusType}`;
      st.textContent = resolvedStatusText;
      body.appendChild(st);
    }

    canvasFlowHostEl = null;
    if (isBusy && busyAction === "generate_minutes") {
      canvasFlowHostEl = document.createElement("div");
      body.appendChild(canvasFlowHostEl);
      updateCanvasFlowHost();
    }

    if (mode === "vtt") {
      const speakers = Array.from(new Set(cuesState.map((c) => c.speaker || "Speaker_1")));
      {
        const spkCard = document.createElement("div");
        spkCard.className = "a2ui-card";
        const spkHeadRow = document.createElement("div");
        spkHeadRow.style.display = "flex";
        spkHeadRow.style.alignItems = "center";
        spkHeadRow.style.gap = "8px";

        const spkToggle = document.createElement("button");
        spkToggle.type = "button";
        spkToggle.className = "a2ui-collapsible-head";
        spkToggle.style.flex = "1";
        spkToggle.setAttribute("aria-expanded", isSpeakersOpen ? "true" : "false");
        const spkHeading = document.createElement("span");
        spkHeading.className = "a2ui-section-title";
        spkHeading.textContent = `${t("speakersHeading")} (${speakers.length})`;
        const spkChevron = document.createElement("span");
        spkChevron.className = "a2ui-collapsible-chevron";
        spkChevron.textContent = isSpeakersOpen ? "▲" : "▼";
        spkToggle.append(spkHeading, spkChevron);
        spkToggle.onclick = () => {
          isSpeakersOpen = !isSpeakersOpen;
          renderPanelPreserveScroll();
        };
        spkHeadRow.appendChild(spkToggle);

        if (speakerUndoStack.length > 0) {
          const undoSpkBtn = document.createElement("button");
          undoSpkBtn.type = "button";
          undoSpkBtn.className = "a2ui-btn a2ui-btn-secondary";
          undoSpkBtn.style.padding = "4px 8px";
          undoSpkBtn.style.fontSize = "12px";
          undoSpkBtn.textContent = t("speakerUndoBtn");
          undoSpkBtn.onclick = () => undoSpeakerRename();
          spkHeadRow.appendChild(undoSpkBtn);
        }
        spkCard.appendChild(spkHeadRow);

        if (isSpeakersOpen) {
          if (speakers.length === 0) {
            const emptyMsg = document.createElement("div");
            emptyMsg.style.fontSize = "12px";
            emptyMsg.style.opacity = "0.75";
            emptyMsg.style.padding = "6px 2px";
            emptyMsg.textContent = t("speakerEmptyState");
            spkCard.appendChild(emptyMsg);
          } else {
            const countsMap = new Map();
            cuesState.forEach((c) => {
              const s = String(c?.speaker || "").trim();
              if (s) countsMap.set(s, (countsMap.get(s) || 0) + 1);
            });
            const roleOptions = [
              { val: "", label: t("speakerRoleNone") },
              { val: "Pengerusi", label: t("speakerRoleChair") },
              { val: "Setiausaha", label: t("speakerRoleSecretary") },
              { val: "Ahli", label: t("speakerRoleMember") },
              { val: "Pembentang", label: t("speakerRolePresenter") },
            ];
            speakers.forEach((spk) => {
              const row = document.createElement("div");
              row.className = "a2ui-speaker-row";
              row.style.flexWrap = "wrap";
              row.style.gap = "6px";

              const lbl = document.createElement("span");
              lbl.className = "a2ui-speaker-label";
              lbl.title = spk;
              lbl.textContent = `${spk} · ${t("speakerSegmentsCount", { count: countsMap.get(spk) || 0 })}`;

              const sampleBtn = document.createElement("button");
              sampleBtn.type = "button";
              sampleBtn.className = "a2ui-btn a2ui-btn-secondary a2ui-sample-btn";
              sampleBtn.dataset.speaker = spk;
              sampleBtn.style.padding = "4px 8px";
              sampleBtn.style.fontSize = "12px";
              const isPlayingThis = activeSampleSpeaker === spk && audioEl && !audioEl.paused;
              sampleBtn.textContent = isPlayingThis ? `■ ${t("speakerStopSample")}` : `▶ ${t("speakerPlaySample")}`;
              if (!audioEl) {
                sampleBtn.disabled = true;
                sampleBtn.title = t("speakerNoAudioSample");
              } else {
                sampleBtn.onclick = () => toggleSpeakerSample(spk);
              }

              const inp = document.createElement("input");
              inp.type = "text";
              inp.className = "a2ui-input";
              inp.style.flex = "1";
              inp.style.minWidth = "130px";
              inp.placeholder = t("speakerPlaceholder");

              const roleSel = document.createElement("select");
              roleSel.className = "a2ui-input";
              roleSel.style.width = "auto";
              roleSel.style.minWidth = "146px";
              roleSel.style.whiteSpace = "nowrap";
              roleSel.style.flexShrink = "0";
              roleOptions.forEach((opt) => {
                const o = document.createElement("option");
                o.value = opt.val;
                o.textContent = opt.label;
                roleSel.appendChild(o);
              });

              const applyBtn = document.createElement("button");
              applyBtn.type = "button";
              applyBtn.className = "a2ui-btn a2ui-btn-secondary";
              applyBtn.textContent = t("renameBtn");
              applyBtn.onclick = () => {
                bulkRenameSpeaker(spk, inp.value, roleSel.value);
              };
              inp.addEventListener("keydown", (ev) => {
                if (ev.key === "Enter") {
                  ev.preventDefault();
                  bulkRenameSpeaker(spk, inp.value, roleSel.value);
                }
              });

              row.append(lbl, sampleBtn, inp, roleSel, applyBtn);
              spkCard.appendChild(row);
            });
          }
        }
        body.appendChild(spkCard);
      }

      const cueCard = document.createElement("div");
      cueCard.className = "a2ui-card";
      const cueHead = document.createElement("div");
      cueHead.className = "a2ui-seg-head";
      const cueTitle = document.createElement("span");
      cueTitle.className = "a2ui-section-title";
      cueTitle.textContent = t("segmentsHeading");

      const cueHeadActions = document.createElement("div");
      cueHeadActions.className = "a2ui-seg-head-actions";

      const findToggleBtn = document.createElement("button");
      findToggleBtn.type = "button";
      findToggleBtn.className = `a2ui-btn a2ui-btn-secondary${isFindReplaceOpen ? " a2ui-btn-toggle-active" : ""}`;
      findToggleBtn.style.padding = "5px 10px";
      findToggleBtn.setAttribute("aria-expanded", isFindReplaceOpen ? "true" : "false");
      setButtonIconLabel(findToggleBtn, SVG.search, t("findReplaceBtn"));

      const addBtn = document.createElement("button");
      addBtn.type = "button";
      addBtn.className = "a2ui-btn a2ui-btn-secondary";
      addBtn.style.padding = "5px 10px";
      setButtonIconLabel(addBtn, SVG.plus, t("addSegmentBtn"));
      addBtn.onclick = () => {
        const lastCue = cuesState.length ? cuesState[cuesState.length - 1] : null;
        const lastEnd = lastCue ? Number(lastCue.end || 0) : 0;
        const lastSpeaker = (lastCue && String(lastCue.speaker || "").trim()) || "Speaker_1";
        const newId = `cue_${Date.now()}`;
        cuesState.push({
          id: newId,
          start: Number(lastEnd.toFixed(2)),
          end: Number((lastEnd + 3).toFixed(2)),
          speaker: lastSpeaker,
          text: "",
        });
        pendingFocusCueId = newId;
        setUnsavedChanges(true);
        renderPanel();
      };

      const rsiNormBtn = document.createElement("button");
      rsiNormBtn.type = "button";
      rsiNormBtn.className = "a2ui-btn a2ui-btn-secondary";
      rsiNormBtn.style.padding = "5px 10px";
      rsiNormBtn.disabled = isRsiNormalizing || isBusy;
      rsiNormBtn.textContent = isRsiNormalizing ? t("rsiNormalizingBtn") : t("rsiNormalizeBtn");
      rsiNormBtn.onclick = () => runRsiNormalizeOnVtt();

      cueHeadActions.append(rsiNormBtn);

      if (preRsiCuesSnapshot) {
        const rsiUndoBtn = document.createElement("button");
        rsiUndoBtn.type = "button";
        rsiUndoBtn.className = "a2ui-btn a2ui-btn-secondary";
        rsiUndoBtn.style.padding = "5px 10px";
        rsiUndoBtn.textContent = t("rsiUndoBtn");
        rsiUndoBtn.onclick = () => undoRsiNormalizeOnVtt();
        cueHeadActions.append(rsiUndoBtn);
      }

      cueHeadActions.append(findToggleBtn, addBtn);
      cueHead.append(cueTitle, cueHeadActions);
      cueCard.appendChild(cueHead);

      // Compact inline RSI summary strip, offline notice & Tier 2 suggestion chips
      if (rsiOfflineNotice || rsiSummaryText || (rsiSuggestions && rsiSuggestions.length > 0)) {
        const rsiStrip = document.createElement("div");
        rsiStrip.className = "rsi-inline-strip";
        if (rsiOfflineNotice) {
          const offEl = document.createElement("div");
          offEl.className = "rsi-offline-notice";
          offEl.textContent = rsiOfflineNotice;
          rsiStrip.appendChild(offEl);
        }
        if (rsiSummaryText) {
          const sumEl = document.createElement("div");
          sumEl.className = "rsi-summary-text";
          sumEl.textContent = rsiSummaryText;
          rsiStrip.appendChild(sumEl);
        }
        if (rsiSuggestions && rsiSuggestions.length > 0) {
          const chipsWrap = document.createElement("div");
          chipsWrap.className = "rsi-chips-wrap";
          rsiSuggestions.forEach((sug) => {
            const chip = document.createElement("div");
            chip.className = "rsi-suggestion-chip";
            const lbl = document.createElement("span");
            lbl.textContent = `${sug.source_text} → ${sug.target_text}`;
            const accBtn = document.createElement("button");
            accBtn.type = "button";
            accBtn.className = "rsi-chip-btn rsi-chip-accept";
            accBtn.textContent = t("rsiAccept");
            accBtn.onclick = () => handleRsiSuggestionDecision(sug, "accept");
            const rejBtn = document.createElement("button");
            rejBtn.type = "button";
            rejBtn.className = "rsi-chip-btn rsi-chip-reject";
            rejBtn.textContent = t("rsiReject");
            rejBtn.onclick = () => handleRsiSuggestionDecision(sug, "reject");
            chip.append(lbl, accBtn, rejBtn);
            chipsWrap.appendChild(chip);
          });
          rsiStrip.appendChild(chipsWrap);
        }
        cueCard.appendChild(rsiStrip);
      }

      // Collapsible Find & Replace bar
      const findBar = document.createElement("div");
      findBar.className = `a2ui-find-bar${isFindReplaceOpen ? " open" : ""}`;

      const findInputs = document.createElement("div");
      findInputs.className = "a2ui-find-inputs";

      const findInp = document.createElement("input");
      findInp.type = "text";
      findInp.className = "a2ui-input";
      findInp.placeholder = t("findPlaceholder");
      findInp.setAttribute("aria-label", t("findAria"));
      findInp.value = findQuery;

      const replaceInp = document.createElement("input");
      replaceInp.type = "text";
      replaceInp.className = "a2ui-input";
      replaceInp.placeholder = t("replacePlaceholder");
      replaceInp.setAttribute("aria-label", t("replaceAria"));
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
      findStatusEl.textContent = findStatusI18n ? t(findStatusI18n.key, findStatusI18n.vars) : findStatusMsg;

      findMeta.append(matchBadge, findStatusEl);

      const replaceAllBtn = document.createElement("button");
      replaceAllBtn.type = "button";
      replaceAllBtn.className = "a2ui-btn a2ui-btn-secondary";
      replaceAllBtn.style.padding = "5px 10px";
      replaceAllBtn.textContent = t("replaceAllBtn");

      const cueTextareaEls = [];

      const refreshFindCounter = () => {
        const count = countFindMatches(findQuery);
        matchBadge.textContent = t("matchesCount", { count });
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
        findStatusI18n = { key: "matchesReplaced", vars: { count: total } };
        findStatusMsg = t("matchesReplaced", { count: total });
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

        const spkWrap = document.createElement("span");
        spkWrap.style.display = "inline-flex";
        spkWrap.style.alignItems = "center";
        spkWrap.style.gap = "4px";

        const curSpk = String(cue.speaker || "Speaker_1").trim() || "Speaker_1";
        const spkSel = document.createElement("select");
        spkSel.className = "a2ui-input";
        spkSel.style.width = "164px";
        spkSel.setAttribute("aria-label", t("segmentSpeakerAria"));
        const spkOpts = speakers.includes(curSpk) ? speakers : [curSpk, ...speakers];
        spkOpts.forEach((sOpt) => {
          const o = document.createElement("option");
          o.value = sOpt;
          o.textContent = sOpt;
          if (sOpt === curSpk) o.selected = true;
          spkSel.appendChild(o);
        });
        const addNewOpt = document.createElement("option");
        addNewOpt.value = "__ADD_NEW__";
        addNewOpt.textContent = t("speakerAddNewOption");
        spkSel.appendChild(addNewOpt);

        const spkInp = document.createElement("input");
        spkInp.type = "text";
        spkInp.className = "a2ui-input";
        spkInp.style.width = "148px";
        spkInp.style.display = "none";
        spkInp.placeholder = t("speakerPlaceholder");
        spkInp.setAttribute("aria-label", t("segmentSpeakerAria"));

        const commitCustomSpeaker = () => {
          const cleaned = sanitizeSpeakerName(spkInp.value);
          if (cleaned && cleaned !== cuesState[idx].speaker) {
            cuesState[idx].speaker = cleaned;
            setUnsavedChanges(true);
            renderPanelPreserveScroll();
          } else {
            spkInp.style.display = "none";
            spkSel.value = curSpk;
          }
        };

        spkSel.onchange = (e) => {
          if (e.target.value === "__ADD_NEW__") {
            spkInp.style.display = "inline-block";
            spkInp.value = "";
            spkInp.focus();
            return;
          }
          const nextSpk = sanitizeSpeakerName(e.target.value);
          if (nextSpk && cuesState[idx].speaker !== nextSpk) {
            cuesState[idx].speaker = nextSpk;
            setUnsavedChanges(true);
            renderPanelPreserveScroll();
          }
        };
        spkInp.onkeydown = (ev) => {
          if (ev.key === "Enter") {
            ev.preventDefault();
            commitCustomSpeaker();
          } else if (ev.key === "Escape") {
            spkInp.style.display = "none";
            spkSel.value = curSpk;
          }
        };
        spkInp.onblur = () => commitCustomSpeaker();
        spkWrap.append(spkSel, spkInp);

        const delBtn = document.createElement("button");
        delBtn.type = "button";
        delBtn.className = "a2ui-btn-danger";
        delBtn.style.marginLeft = "auto";
        delBtn.title = t("deleteSegment");
        delBtn.setAttribute("aria-label", t("deleteSegment"));
        delBtn.innerHTML = SVG.trash;
        delBtn.onclick = () => {
          const [removed] = cuesState.splice(idx, 1);
          if (removed) {
            lastDeletedSegment = { cue: removed, index: idx };
            if (undoToastTimer) clearTimeout(undoToastTimer);
            undoToastTimer = setTimeout(() => {
              lastDeletedSegment = null;
              undoToastTimer = null;
              const existingToast = vttView.querySelector(".a2ui-undo-toast");
              if (existingToast) existingToast.remove();
            }, 5500);
          }
          setUnsavedChanges(true);
          renderPanel();
        };

        top.append(spkWrap, delBtn);

        const tsRow = document.createElement("div");
        tsRow.className = "a2ui-cue-ts-row";

        // Start stepper group
        const startGroup = document.createElement("div");
        startGroup.className = "a2ui-ts-group";

        const startMinus = document.createElement("button");
        startMinus.type = "button";
        startMinus.className = "a2ui-ts-step";
        startMinus.title = t("minusHalfSec");
        startMinus.setAttribute("aria-label", t("minusHalfSecStartAria"));
        startMinus.innerHTML = SVG.minus;

        const startBtn = document.createElement("button");
        startBtn.type = "button";
        startBtn.className = "a2ui-ts-btn";
        startBtn.title = t("playFromSegmentStart");
        const startLabel = document.createElement("span");
        startLabel.textContent = fmtSec(cue.start);
        startBtn.innerHTML = SVG.play;
        startBtn.appendChild(startLabel);
        startBtn.onclick = () => playFrom(cue.start, cue.id, null);

        const startPlus = document.createElement("button");
        startPlus.type = "button";
        startPlus.className = "a2ui-ts-step";
        startPlus.title = t("plusHalfSec");
        startPlus.setAttribute("aria-label", t("plusHalfSecStartAria"));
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
        startMinus.onclick = () => { nudgeStart(-0.5); refreshCueOverlapWarnings(); };
        startPlus.onclick = () => { nudgeStart(0.5); refreshCueOverlapWarnings(); };

        startGroup.append(startMinus, startBtn, startPlus);

        // End stepper group
        const endGroup = document.createElement("div");
        endGroup.className = "a2ui-ts-group";

        const endMinus = document.createElement("button");
        endMinus.type = "button";
        endMinus.className = "a2ui-ts-step";
        endMinus.title = t("minusHalfSec");
        endMinus.setAttribute("aria-label", t("minusHalfSecEndAria"));
        endMinus.innerHTML = SVG.minus;

        const endBtn = document.createElement("button");
        endBtn.type = "button";
        endBtn.className = "a2ui-ts-btn a2ui-ts-btn-end";
        endBtn.title = t("previewLastSegment");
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
        endPlus.title = t("plusHalfSec");
        endPlus.setAttribute("aria-label", t("plusHalfSecEndAria"));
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
        endMinus.onclick = () => { nudgeEnd(-0.5); refreshCueOverlapWarnings(); };
        endPlus.onclick = () => { nudgeEnd(0.5); refreshCueOverlapWarnings(); };

        endGroup.append(endMinus, endBtn, endPlus);

        const tsMenuBtn = document.createElement("button");
        tsMenuBtn.type = "button";
        tsMenuBtn.className = "a2ui-ts-menu-btn";
        tsMenuBtn.title = t("timestampOptions");
        tsMenuBtn.setAttribute("aria-label", t("timestampOptions"));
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
          lbl.textContent = field === "start" ? t("startLabel") : t("endLabel");

          const inp = document.createElement("input");
          inp.type = "text";
          inp.className = "a2ui-input a2ui-ts-inline-input";
          inp.value = fmtSec(field === "start" ? cue.start : cue.end);
          inp.setAttribute("aria-label", field === "start" ? t("startTimestampAria") : t("endTimestampAria"));

          const saveInlineBtn = document.createElement("button");
          saveInlineBtn.type = "button";
          saveInlineBtn.className = "a2ui-ts-inline-btn a2ui-ts-inline-save";
          saveInlineBtn.title = t("saveTimestamp");
          saveInlineBtn.setAttribute("aria-label", t("saveTimestamp"));
          saveInlineBtn.innerHTML = SVG.check;

          const cancelBtn = document.createElement("button");
          cancelBtn.type = "button";
          cancelBtn.className = "a2ui-ts-inline-btn a2ui-ts-inline-close";
          cancelBtn.title = t("cancel");
          cancelBtn.setAttribute("aria-label", t("cancel"));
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
            refreshCueOverlapWarnings();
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
          setButtonIconLabel(editStartBtn, SVG.edit, t("startTime"));
          editStartBtn.onclick = () => showInlineEditor("start");

          const editEndBtn = document.createElement("button");
          editEndBtn.type = "button";
          editEndBtn.className = "a2ui-ts-inline-btn";
          setButtonIconLabel(editEndBtn, SVG.edit, t("endTime"));
          editEndBtn.onclick = () => showInlineEditor("end");

          const pickerCloseBtn = document.createElement("button");
          pickerCloseBtn.type = "button";
          pickerCloseBtn.className = "a2ui-ts-inline-btn a2ui-ts-inline-close";
          pickerCloseBtn.title = t("close");
          pickerCloseBtn.setAttribute("aria-label", t("closeTimestampOptions"));
          pickerCloseBtn.innerHTML = SVG.x;
          pickerCloseBtn.onclick = closeInlineBar;

          inlineBar.append(editStartBtn, editEndBtn, pickerCloseBtn);
          inlineBar.onkeydown = (ev) => {
            if (ev.key === "Escape") {
              ev.preventDefault();
              ev.stopPropagation();
              closeInlineBar();
            }
          };
          try {
            editStartBtn.focus({ preventScroll: true });
          } catch {}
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
        txt.setAttribute("aria-label", t("segmentTextAria"));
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
      ensureRagRefStyles();
      const m = currentSurface?.minutes_data || dm.minutes_data || dm.minutes || {};
      const meta = m.metadata && typeof m.metadata === "object" ? m.metadata : {};

      const isMissing5W1HVal = (v) => {
        const s = String(v || "").trim().toLowerCase();
        if (!s) return true;
        if (s.includes("tidak dinyatakan")) return true;
        return (
          s === "segera / tbd" ||
          s === "tbd" ||
          s === "n/a" ||
          s === "-" ||
          s === "untuk pengesahan urus setia berdasarkan rekod kehadiran rasmi"
        );
      };

      const rawActionList = Array.isArray(m.tindakan_susulan)
        ? m.tindakan_susulan
        : Array.isArray(m.action_items)
          ? m.action_items
          : [];

      if (qfDraftJobId !== currentJobId || !qfDraft) {
        qfDraftJobId = currentJobId;
        qfDraft = {
          title: isMissing5W1HVal(m.title) ? "" : String(m.title || ""),
          tarikh: isMissing5W1HVal(m.tarikh) ? "" : String(m.tarikh || ""),
          masa: isMissing5W1HVal(m.masa) ? "" : String(m.masa || ""),
          tempat: isMissing5W1HVal(m.tempat || meta.tempat_platform)
            ? ""
            : String(m.tempat || meta.tempat_platform || ""),
          pengerusi: isMissing5W1HVal(m.pengerusi) ? "" : String(m.pengerusi || ""),
          actionUpdates: rawActionList.map((a) => ({
            who: isMissing5W1HVal(a?.pihak_berkaitan || a?.assignee)
              ? ""
              : String(a?.pihak_berkaitan || a?.assignee || ""),
            when: isMissing5W1HVal(a?.sasaran_status || a?.deadline)
              ? ""
              : String(a?.sasaran_status || a?.deadline || ""),
          })),
        };
        const hasAnyMissingMeta =
          isMissing5W1HVal(m.title) ||
          isMissing5W1HVal(m.tarikh) ||
          isMissing5W1HVal(m.masa) ||
          isMissing5W1HVal(m.tempat || meta.tempat_platform) ||
          isMissing5W1HVal(m.pengerusi);
        const hasAnyMissingAction = rawActionList.some(
          (a) =>
            isMissing5W1HVal(a?.pihak_berkaitan || a?.assignee) ||
            isMissing5W1HVal(a?.sasaran_status || a?.deadline)
        );
        qfShowAll = !(hasAnyMissingMeta || hasAnyMissingAction);
      }

      // Live preview references updated synchronously on input events via .textContent
      const liveRefs = {
        titleEl: null,
        dateTimeEl: null,
        venueEl: null,
        chairEl: null,
        actionCells: [],
      };

      const syncLivePreview = () => {
        if (liveRefs.titleEl) {
          liveRefs.titleEl.textContent =
            String(qfDraft.title || "").trim() ||
            String(m.title || t("meetingMinutesFallback"));
        }
        if (liveRefs.dateTimeEl) {
          const dtParts = [
            String(qfDraft.tarikh || "").trim(),
            String(qfDraft.masa || "").trim(),
          ].filter(Boolean);
          liveRefs.dateTimeEl.textContent =
            dtParts.join(", ") || String(meta.tarikh_masa || "Tidak dinyatakan");
        }
        if (liveRefs.venueEl) {
          liveRefs.venueEl.textContent =
            String(qfDraft.tempat || "").trim() ||
            String(meta.tempat_platform || "Tidak dinyatakan");
        }
        if (liveRefs.chairEl) {
          liveRefs.chairEl.textContent =
            String(qfDraft.pengerusi || "").trim() ||
            String(meta.pengerusi_kehadiran || "Tidak dinyatakan");
        }
        liveRefs.actionCells.forEach((cellPair, idx) => {
          const orig = rawActionList[idx] || {};
          const upd = (qfDraft.actionUpdates && qfDraft.actionUpdates[idx]) || {};
          if (cellPair.whoTd) {
            cellPair.whoTd.textContent =
              String(upd.who || "").trim() ||
              String(orig.pihak_berkaitan || orig.assignee || "");
          }
          if (cellPair.whenTd) {
            cellPair.whenTd.textContent =
              String(upd.when || "").trim() ||
              String(orig.sasaran_status || orig.deadline || "");
          }
        });
      };

      // Collapsible Quick-Fill 5W1H Panel (Agent 2 Minutes Mode Only)
      const qfCard = document.createElement("div");
      qfCard.className = "a2ui-card";
      qfCard.dataset.plaudQuickFill5w1h = "true";

      const qfHeadRow = document.createElement("div");
      qfHeadRow.style.cssText = "display:flex;align-items:center;gap:8px;flex-wrap:wrap;";

      const qfToggleBtn = document.createElement("button");
      qfToggleBtn.type = "button";
      qfToggleBtn.className = "a2ui-collapsible-head";
      qfToggleBtn.style.flex = "1";
      qfToggleBtn.setAttribute("aria-expanded", qfIsOpen ? "true" : "false");
      const qfTitleSpan = document.createElement("span");
      qfTitleSpan.className = "a2ui-section-title";
      qfTitleSpan.textContent = t("qfTitle");
      const qfChevron = document.createElement("span");
      qfChevron.className = "a2ui-collapsible-chevron";
      qfChevron.textContent = qfIsOpen ? "▲" : "▼";
      qfToggleBtn.append(qfTitleSpan, qfChevron);
      qfToggleBtn.onclick = () => {
        qfIsOpen = !qfIsOpen;
        renderPanelPreserveScroll();
      };
      qfHeadRow.appendChild(qfToggleBtn);

      if (qfIsOpen) {
        const filterBtn = document.createElement("button");
        filterBtn.type = "button";
        filterBtn.className = "a2ui-btn a2ui-btn-secondary";
        filterBtn.style.cssText = "padding:4px 8px;font-size:11.5px;";
        filterBtn.textContent = qfShowAll ? t("qfFilterMissingOnly") : t("qfFilterShowAll");
        filterBtn.onclick = () => {
          qfShowAll = !qfShowAll;
          renderPanelPreserveScroll();
        };
        qfHeadRow.appendChild(filterBtn);
      }
      qfCard.appendChild(qfHeadRow);

      if (qfIsOpen) {
        const qfFieldsSpec = [
          { key: "title", label: t("qfLabelWhat"), orig: m.title },
          { key: "tarikh", label: t("qfLabelWhenDate"), orig: m.tarikh },
          { key: "masa", label: t("qfLabelWhenTime"), orig: m.masa },
          { key: "tempat", label: t("qfLabelWhere"), orig: m.tempat || meta.tempat_platform },
          { key: "pengerusi", label: t("qfLabelWho"), orig: m.pengerusi },
        ];

        const qfGrid = document.createElement("div");
        qfGrid.style.cssText =
          "display:grid;grid-template-columns:repeat(auto-fit,minmax(200px,1fr));gap:8px;margin-top:8px;";

        let visibleFieldCount = 0;
        qfFieldsSpec.forEach((spec) => {
          const origMissing = isMissing5W1HVal(spec.orig);
          if (!qfShowAll && !origMissing) return;
          visibleFieldCount += 1;

          const wrap = document.createElement("div");
          wrap.style.cssText = "display:flex;flex-direction:column;gap:4px;";

          const lblRow = document.createElement("div");
          lblRow.style.cssText = "display:flex;align-items:center;justify-content:space-between;gap:6px;";
          const lbl = document.createElement("label");
          lbl.style.cssText = "font-size:11.5px;font-weight:600;color:var(--plaud-text);";
          lbl.textContent = spec.label;

          const badge = document.createElement("span");
          badge.style.cssText = origMissing
            ? "font-size:10.5px;padding:1px 6px;border-radius:999px;background:rgba(245,158,11,0.18);color:#d97706;font-weight:600;"
            : "font-size:10.5px;padding:1px 6px;border-radius:999px;background:rgba(16,185,129,0.15);color:#059669;font-weight:600;";
          badge.textContent = origMissing ? t("qfMissingBadge") : t("qfDetectedBadge");
          lblRow.append(lbl, badge);

          const inp = document.createElement("input");
          inp.type = "text";
          inp.className = "a2ui-input";
          inp.value = String(qfDraft[spec.key] || "");
          inp.placeholder = spec.label;
          inp.disabled = qfApplying;
          inp.addEventListener("input", () => {
            qfDraft[spec.key] = inp.value;
            syncLivePreview();
          });

          wrap.append(lblRow, inp);
          qfGrid.appendChild(wrap);
        });

        if (visibleFieldCount > 0) {
          qfCard.appendChild(qfGrid);
        }

        // Section 4 missing action item assignees/deadlines
        const actionRowsToRender = rawActionList
          .map((a, idx) => ({
            idx,
            a,
            missingWho: isMissing5W1HVal(a?.pihak_berkaitan || a?.assignee),
            missingWhen: isMissing5W1HVal(a?.sasaran_status || a?.deadline),
          }))
          .filter((item) => qfShowAll || item.missingWho || item.missingWhen);

        if (actionRowsToRender.length > 0) {
          const actHead = document.createElement("div");
          actHead.className = "a2ui-section-title";
          actHead.style.cssText = "margin-top:10px;font-size:11.5px;";
          actHead.textContent = t("qfActionItemsHeading");
          qfCard.appendChild(actHead);

          actionRowsToRender.forEach(({ idx, a, missingWho, missingWhen }) => {
            const rowBox = document.createElement("div");
            rowBox.style.cssText =
              "margin-top:6px;padding:6px 8px;border:1px solid var(--plaud-border);border-radius:6px;display:flex;flex-direction:column;gap:6px;";
            const taskLbl = document.createElement("div");
            taskLbl.style.cssText = "font-size:11.5px;color:var(--plaud-text);font-weight:500;";
            taskLbl.textContent = `#${idx + 1} ${String(a?.tindakan || a?.task || "")}`;
            rowBox.appendChild(taskLbl);

            const inputsRow = document.createElement("div");
            inputsRow.style.cssText = "display:grid;grid-template-columns:1fr 1fr;gap:6px;";

            if (!qfDraft.actionUpdates[idx]) {
              qfDraft.actionUpdates[idx] = { who: "", when: "" };
            }

            const whoInp = document.createElement("input");
            whoInp.type = "text";
            whoInp.className = "a2ui-input";
            whoInp.placeholder = t("qfColWho");
            whoInp.value = String(qfDraft.actionUpdates[idx].who || "");
            whoInp.disabled = qfApplying;
            if (missingWho) whoInp.style.borderColor = "#d97706";
            whoInp.addEventListener("input", () => {
              qfDraft.actionUpdates[idx].who = whoInp.value;
              syncLivePreview();
            });

            const whenInp = document.createElement("input");
            whenInp.type = "text";
            whenInp.className = "a2ui-input";
            whenInp.placeholder = t("qfColWhen");
            whenInp.value = String(qfDraft.actionUpdates[idx].when || "");
            whenInp.disabled = qfApplying;
            if (missingWhen) whenInp.style.borderColor = "#d97706";
            whenInp.addEventListener("input", () => {
              qfDraft.actionUpdates[idx].when = whenInp.value;
              syncLivePreview();
            });

            inputsRow.append(whoInp, whenInp);
            rowBox.appendChild(inputsRow);
            qfCard.appendChild(rowBox);
          });
        } else if (visibleFieldCount === 0) {
          const doneMsg = document.createElement("div");
          doneMsg.style.cssText = "font-size:12px;color:#059669;margin-top:6px;";
          doneMsg.textContent = t("qfAllComplete");
          qfCard.appendChild(doneMsg);
        }

        const qfBtnRow = document.createElement("div");
        qfBtnRow.style.cssText = "display:flex;align-items:center;gap:8px;margin-top:10px;flex-wrap:wrap;";

        const applyQfBtn = document.createElement("button");
        applyQfBtn.type = "button";
        applyQfBtn.className = "a2ui-btn a2ui-btn-primary";
        applyQfBtn.disabled = qfApplying || isBusy;
        applyQfBtn.textContent = qfApplying ? t("qfApplyingBtn") : t("qfApplyBtn");
        applyQfBtn.onclick = async () => {
          if (qfApplying || !currentJobId) return;
          qfApplying = true;
          renderPanelPreserveScroll();
          try {
            const actionUpdatesPayload = [];
            (qfDraft.actionUpdates || []).forEach((u, idx) => {
              const who = String(u?.who || "").trim();
              const when = String(u?.when || "").trim();
              if (who || when) {
                const entry = { index: idx };
                if (who) entry.who = who;
                if (when) entry.when = when;
                actionUpdatesPayload.push(entry);
              }
            });
            const res = await fetch(`${API_BASE}/api/v1/canvas/${encodeURIComponent(currentJobId)}/action`, {
              method: "POST",
              headers: { "Content-Type": "application/json" },
              body: JSON.stringify({
                action: "apply_quick_fill_5w1h",
                template_id: selectedTemplateId || "default",
                fields: {
                  title: String(qfDraft.title || "").trim(),
                  tarikh: String(qfDraft.tarikh || "").trim(),
                  masa: String(qfDraft.masa || "").trim(),
                  tempat: String(qfDraft.tempat || "").trim(),
                  pengerusi: String(qfDraft.pengerusi || "").trim(),
                },
                action_item_updates: actionUpdatesPayload,
              }),
            });
            const data = await res.json();
            if (!res.ok) {
              throw new Error(data?.detail || `HTTP ${res.status}`);
            }
            if (data.surface) {
              currentSurface = data.surface;
            }
            qfDraft = null;
            statusMsg = "";
            statusI18n = { key: "qfSuccessNotice", vars: {} };
            statusType = "success";
            if (pdfIframeEl && data.pdf_download_url) {
              const safeUrl = sanitizeHttpUrl(data.pdf_download_url);
              if (safeUrl) {
                const sep = safeUrl.includes("?") ? "&" : "?";
                pdfIframeEl.src = `${safeUrl}${sep}v=${Date.now()}`;
              }
            }
          } catch (err) {
            statusMsg = "";
            statusI18n = { key: "qfErrorNotice", vars: { error: err?.message || String(err) } };
            statusType = "error";
          } finally {
            qfApplying = false;
            renderPanelPreserveScroll();
          }
        };

        const resetQfBtn = document.createElement("button");
        resetQfBtn.type = "button";
        resetQfBtn.className = "a2ui-btn a2ui-btn-secondary";
        resetQfBtn.disabled = qfApplying;
        resetQfBtn.textContent = t("qfResetBtn");
        resetQfBtn.onclick = () => {
          qfDraft = null;
          renderPanelPreserveScroll();
        };

        qfBtnRow.append(applyQfBtn, resetQfBtn);
        qfCard.appendChild(qfBtnRow);
      }

      body.appendChild(createTemplateSelectorBar());
      body.appendChild(qfCard);

      const minCard = document.createElement("div");
      minCard.className = "a2ui-card";

      const mTitleRow = document.createElement("div");
      mTitleRow.style.cssText = "display:flex;align-items:center;justify-content:space-between;gap:8px;margin-bottom:8px;";
      const mTitle = document.createElement("h4");
      mTitle.style.cssText = "margin:0;font-size:15px;color:var(--plaud-text);";
      mTitle.textContent = String(m.title || t("meetingMinutesFallback"));
      liveRefs.titleEl = mTitle;
      const liveBadge = document.createElement("span");
      liveBadge.style.cssText =
        "font-size:10.5px;padding:2px 6px;border-radius:999px;background:rgba(59,130,246,0.14);color:#2563eb;font-weight:600;flex-shrink:0;";
      liveBadge.textContent = t("qfLivePreviewBadge");
      mTitleRow.append(mTitle, liveBadge);
      minCard.appendChild(mTitleRow);

      // Synchronized 5W1H Metadata Header Preview
      const metaBox = document.createElement("div");
      metaBox.style.cssText =
        "display:grid;grid-template-columns:auto 1fr;gap:4px 10px;font-size:12px;margin-bottom:10px;padding:8px;border-radius:6px;background:var(--plaud-surface-2,rgba(127,127,127,0.08));";
      const addMetaRow = (labelText, initialVal) => {
        const kEl = document.createElement("strong");
        kEl.style.color = "var(--plaud-text-muted)";
        kEl.textContent = `${labelText}:`;
        const vEl = document.createElement("span");
        vEl.style.color = "var(--plaud-text)";
        vEl.textContent = String(initialVal || "Tidak dinyatakan");
        metaBox.append(kEl, vEl);
        return vEl;
      };
      liveRefs.dateTimeEl = addMetaRow(t("qfMetaDateTime"), meta.tarikh_masa);
      liveRefs.venueEl = addMetaRow(t("qfMetaVenue"), meta.tempat_platform);
      liveRefs.chairEl = addMetaRow(t("qfMetaChair"), meta.pengerusi_kehadiran);
      minCard.appendChild(metaBox);

      if (m.executive_summary) {
        const mSum = document.createElement("div");
        mSum.style.cssText = "font-size:12.5px;color:var(--plaud-text-muted);margin-bottom:10px;line-height:1.5;";
        mSum.textContent = String(m.executive_summary);
        minCard.appendChild(mSum);
      }

      const createPastRefTriggerBtn = (topicText) => {
        const btn = document.createElement("button");
        btn.type = "button";
        btn.className = "rag-ref-trigger-btn";
        btn.title = t("pastRefTooltip");
        btn.setAttribute("aria-label", t("pastRefTooltip"));
        btn.textContent = "🔍";
        btn.onclick = (ev) => {
          ev.preventDefault();
          ev.stopPropagation();
          openRagRefPanel(topicText);
        };
        return btn;
      };

      // Section 2: Perkara Dibincangkan (Matters Discussed)
      const topicList =
        Array.isArray(m.perkara_dibincangkan) && m.perkara_dibincangkan.length > 0
          ? m.perkara_dibincangkan
          : Array.isArray(m.key_discussion_points)
            ? m.key_discussion_points
            : [];
      if (topicList.length > 0) {
        const tHead = document.createElement("div");
        tHead.className = "a2ui-section-title";
        tHead.style.marginTop = "8px";
        tHead.textContent = t("discussionsHeading");
        minCard.appendChild(tHead);

        const tList = document.createElement("ul");
        tList.className = "rag-ref-topic-list";
        topicList.forEach((topic) => {
          const li = document.createElement("li");
          li.className = "rag-ref-topic-item";
          if (topic && typeof topic === "object") {
            const tajuk = String(topic.tajuk || topic.title || "").trim();
            const subpoints = Array.isArray(topic.subpoints) ? topic.subpoints : [];
            const querySeed = tajuk || String(subpoints[0] || "").trim();

            const row = document.createElement("div");
            row.className = "rag-ref-item-row";
            const titleSpan = document.createElement("span");
            titleSpan.className = "rag-ref-topic-title";
            titleSpan.textContent = tajuk || querySeed;
            row.appendChild(titleSpan);
            if (querySeed) {
              row.appendChild(createPastRefTriggerBtn(querySeed));
            }
            li.appendChild(row);

            if (subpoints.length > 0) {
              const subUl = document.createElement("ul");
              subUl.className = "rag-ref-subpoints";
              subpoints.forEach((sp) => {
                const spText = String(sp || "").trim();
                if (!spText) return;
                const subLi = document.createElement("li");
                subLi.textContent = spText;
                subUl.appendChild(subLi);
              });
              if (subUl.childNodes.length > 0) {
                li.appendChild(subUl);
              }
            }
          } else {
            const textVal = String(topic || "").trim();
            const row = document.createElement("div");
            row.className = "rag-ref-item-row";
            const textSpan = document.createElement("span");
            textSpan.textContent = textVal;
            row.appendChild(textSpan);
            if (textVal) {
              row.appendChild(createPastRefTriggerBtn(textVal));
            }
            li.appendChild(row);
          }
          tList.appendChild(li);
        });
        minCard.appendChild(tList);
      }

      // Section 3: Keputusan Mesyuarat (Meeting Decisions)
      const decisionList = m.keputusan_mesyuarat || m.decisions_made || [];
      if (Array.isArray(decisionList) && decisionList.length > 0) {
        const dHead = document.createElement("div");
        dHead.className = "a2ui-section-title";
        dHead.style.marginTop = "8px";
        dHead.textContent = t("decisionsHeading");
        const ul = document.createElement("ul");
        ul.style.cssText = "margin:4px 0 10px 18px;font-size:12.5px;line-height:1.5;";
        decisionList.forEach((d) => {
          const decText = String(d || "").trim();
          const li = document.createElement("li");
          const row = document.createElement("div");
          row.className = "rag-ref-item-row";
          const txtSpan = document.createElement("span");
          txtSpan.textContent = decText;
          row.appendChild(txtSpan);
          if (decText) {
            row.appendChild(createPastRefTriggerBtn(decText));
          }
          li.appendChild(row);
          ul.appendChild(li);
        });
        minCard.append(dHead, ul);
      }

      const actionList = m.tindakan_susulan || m.action_items || [];
      if (Array.isArray(actionList) && actionList.length > 0) {
        const aHead = document.createElement("div");
        aHead.className = "a2ui-section-title";
        aHead.style.marginTop = "8px";
        aHead.textContent = t("actionItemsHeading");

        const tbl = document.createElement("table");
        tbl.className = "a2ui-table";
        const thead = document.createElement("thead");
        const headRow = document.createElement("tr");
        ["#", t("colAction"), t("colOwner"), t("colTarget")].forEach((col) => {
          const th = document.createElement("th");
          th.textContent = col;
          headRow.appendChild(th);
        });
        thead.appendChild(headRow);

        const tbody = document.createElement("tbody");
        actionList.forEach((a, i) => {
          const tr = document.createElement("tr");
          const tdIdx = document.createElement("td");
          tdIdx.textContent = String(i + 1);
          const tdTask = document.createElement("td");
          tdTask.textContent = String(a?.tindakan || a?.task || "");
          const tdWho = document.createElement("td");
          tdWho.textContent = String(a?.pihak_berkaitan || a?.assignee || "");
          const tdWhen = document.createElement("td");
          tdWhen.textContent = String(a?.sasaran_status || a?.deadline || "");
          tr.append(tdIdx, tdTask, tdWho, tdWhen);
          liveRefs.actionCells[i] = { whoTd: tdWho, whenTd: tdWhen };
          tbody.appendChild(tr);
        });
        tbl.append(thead, tbody);
        minCard.append(aHead, tbl);
      }

      syncLivePreview();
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
      saveBtn.title = t("saveToNextcloudTitle");
      saveBtn.disabled = isBusy;
      setButtonIconLabel(saveBtn, SVG.save, isSaving ? t("saving") : t("saveToNextcloud"));
      saveBtn.onclick = () => runAction("save_vtt_nextcloud");

      const dlVttBtn = document.createElement("button");
      dlVttBtn.type = "button";
      dlVttBtn.className = "a2ui-btn a2ui-btn-secondary";
      dlVttBtn.disabled = isBusy;
      setButtonIconLabel(dlVttBtn, SVG.download, t("downloadVtt"));
      dlVttBtn.onclick = downloadEditedVtt;

      unsavedIndicatorEl = document.createElement("span");
      unsavedIndicatorEl.className = "a2ui-unsaved-indicator";
      unsavedIndicatorEl.style.display = hasUnsavedChanges ? "inline-flex" : "none";
      const unsavedDot = document.createElement("span");
      unsavedDot.className = "a2ui-unsaved-dot";
      unsavedDot.setAttribute("aria-hidden", "true");
      const unsavedTxt = document.createElement("span");
      unsavedTxt.textContent = t("unsavedChanges");
      unsavedIndicatorEl.append(unsavedDot, unsavedTxt);

      footer.append(saveBtn, dlVttBtn, unsavedIndicatorEl);
    } else {
      const safePdfUrl = sanitizeHttpUrl(dm.pdf_download_url);
      if (safePdfUrl) {
        const pdfLink = document.createElement("a");
        pdfLink.className = "a2ui-btn a2ui-btn-primary";
        pdfLink.href = safePdfUrl;
        pdfLink.target = "_blank";
        pdfLink.rel = "noopener noreferrer";
        setButtonIconLabel(pdfLink, SVG.download, t("downloadPdf"));
        footer.appendChild(pdfLink);
      }
      const safeDocxUrl = sanitizeHttpUrl(dm.docx_download_url);
      if (safeDocxUrl) {
        const docxLink = document.createElement("a");
        docxLink.className = "a2ui-btn a2ui-btn-secondary";
        docxLink.href = safeDocxUrl;
        docxLink.target = "_blank";
        docxLink.rel = "noopener noreferrer";
        setButtonIconLabel(docxLink, SVG.download, t("downloadDocx"));
        footer.appendChild(docxLink);
      }
      if (cuesState.length > 0) {
        const backBtn = document.createElement("button");
        backBtn.type = "button";
        backBtn.className = "a2ui-btn a2ui-btn-secondary";
        setButtonIconLabel(backBtn, SVG.arrowLeft, t("reviewTranscript"));
        backBtn.onclick = () => runAction("switch_mode", { mode: "vtt" });
        footer.appendChild(backBtn);
      }
    }
    if (mode === "vtt" && lastDeletedSegment) {
      const undoToast = document.createElement("div");
      undoToast.className = "a2ui-undo-toast";
      undoToast.setAttribute("role", "status");
      const undoMsg = document.createElement("span");
      undoMsg.textContent = currentLang === "bm" ? "Segmen dipadam" : "Segment deleted";
      const undoBtn = document.createElement("button");
      undoBtn.type = "button";
      undoBtn.className = "a2ui-undo-btn";
      undoBtn.textContent = currentLang === "bm" ? "Batal" : "Undo";
      undoBtn.onclick = () => {
        if (!lastDeletedSegment) return;
        const { cue, index } = lastDeletedSegment;
        const insertAt = Math.min(Math.max(0, index), cuesState.length);
        cuesState.splice(insertAt, 0, cue);
        lastDeletedSegment = null;
        if (undoToastTimer) {
          clearTimeout(undoToastTimer);
          undoToastTimer = null;
        }
        setUnsavedChanges(true);
        renderPanel();
      };
      undoToast.append(undoMsg, undoBtn);
      vttView.appendChild(undoToast);
    }
    vttView.appendChild(footer);
    if (mode === "vtt") {
      refreshCueOverlapWarnings();
    }

    if (pendingFocusCueId) {
      const targetId = pendingFocusCueId;
      pendingFocusCueId = null;
      const idx = cuesState.findIndex((c) => c.id === targetId);
      if (idx >= 0 && cueItemEls[idx]) {
        requestAnimationFrame(() => {
          const el = cueItemEls[idx];
          if (!el) return;
          el.scrollIntoView({ behavior: "smooth", block: "center" });
          const ta = el.querySelector("textarea");
          if (ta) ta.focus();
        });
      }
    }
  }

  function refreshCueOverlapWarnings() {
    for (let i = 0; i < cuesState.length; i++) {
      const el = cueItemEls[i];
      if (!el) continue;
      const cue = cuesState[i];
      const start = Number(cue?.start || 0);
      const end = Number(cue?.end || 0);
      const nextCue = i + 1 < cuesState.length ? cuesState[i + 1] : null;
      const nextStart = nextCue ? Number(nextCue.start || 0) : null;

      let warnText = "";
      if (start >= end) {
        warnText =
          currentLang === "bm"
            ? "Masa mula mesti sebelum masa tamat"
            : "Start time must be before end time";
      } else if (nextStart !== null && end > nextStart) {
        warnText =
          currentLang === "bm"
            ? "Cap masa bertindih dengan segmen seterusnya"
            : "Timestamp overlaps with next segment";
      }

      const existing = el.querySelector(".a2ui-cue-warn-badge");
      if (warnText) {
        el.classList.add("a2ui-cue-warn");
        if (existing) {
          existing.textContent = `⚠ ${warnText}`;
        } else {
          const badge = document.createElement("div");
          badge.className = "a2ui-cue-warn-badge";
          badge.setAttribute("role", "status");
          badge.textContent = `⚠ ${warnText}`;
          el.appendChild(badge);
        }
      } else {
        el.classList.remove("a2ui-cue-warn");
        if (existing) existing.remove();
      }
    }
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
      lblSpan.dataset.plaudI18n = "transcriptPreview";
      lblSpan.textContent = t("transcriptPreview");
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

  function sanitizeHttpUrl(rawUrl) {
    const s = String(rawUrl || "").trim();
    if (!s) return null;
    if (/^\/(?!\/)/.test(s)) {
      return s;
    }
    try {
      const parsed = new URL(s, window.location.origin);
      if (parsed.protocol === "http:" || parsed.protocol === "https:") {
        return parsed.href;
      }
    } catch {
      return null;
    }
    return null;
  }

  function extractVttFilenameFromHref(href) {
    if (!href || !href.includes("/api/v1/vtt/")) return null;
    const safeHref = sanitizeHttpUrl(href);
    if (!safeHref) return null;
    try {
      const parsed = new URL(safeHref, window.location.origin);
      if (parsed.protocol !== "http:" && parsed.protocol !== "https:") return null;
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

  function hideStandaloneCanvasLink(canvasLink) {
    if (!canvasLink) return;
    const holder = canvasLink.closest("li, p") || canvasLink;
    if (holder.closest("#plaud-a2ui-panel, #plaud-queue-panel, [data-plaud-vtt-card]")) return;
    holder.style.display = "none";
    holder.dataset.plaudCanvasMerged = "true";
    const listEl = holder.tagName === "LI" ? holder.parentElement : null;
    if (listEl && (listEl.tagName === "UL" || listEl.tagName === "OL")) {
      listEl.style.listStyle = "none";
      listEl.style.paddingLeft = "0";
      const hasVttCardOrHidden = Boolean(
        listEl.querySelector('[data-plaud-vtt-card="true"], [data-plaud-vtt-hidden="true"]'),
      );
      if (!hasVttCardOrHidden) {
        const hasVisibleChild = Array.from(listEl.children).some(
          (ch) => ch.style.display !== "none" && ch.dataset.plaudCanvasMerged !== "true",
        );
        if (!hasVisibleChild) {
          listEl.style.display = "none";
          listEl.dataset.plaudCanvasMerged = "true";
        }
      }
    }
  }

  function extractCanvasJobIdFromContainer(container) {
    if (!container) return null;
    let canvasLink = container.querySelector('a[href*="/api/v1/canvas/"]');
    if (!canvasLink) {
      const msgScope =
        container.closest("article, [data-testid*='message'], .message-render, .markdown") ||
        container.parentElement?.parentElement ||
        container.parentElement;
      if (msgScope) {
        const candidates = msgScope.querySelectorAll('a[href*="/api/v1/canvas/"]');
        for (const c of candidates) {
          if (!c.closest("#plaud-a2ui-panel, #plaud-queue-panel, [data-plaud-vtt-card]")) {
            canvasLink = c;
            break;
          }
        }
      }
    }
    if (!canvasLink) return null;
    const m = (canvasLink.getAttribute("href") || "").match(CANVAS_URL_RE);
    if (!m) return null;
    hideStandaloneCanvasLink(canvasLink);
    return m[1];
  }

  function createOpenCanvasCardBtn(jobId) {
    const btn = document.createElement("button");
    btn.type = "button";
    btn.className = "plaud-vtt-open-canvas";
    btn.dataset.plaudOpenCanvasBtn = "true";
    btn.dataset.jobId = jobId;
    setButtonIconLabel(btn, SVG.panelRight, t("reviewTranscript"));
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

      const safeVttHref = sanitizeHttpUrl(href);
      if (!safeVttHref) return;

      const dlBtn = document.createElement("a");
      dlBtn.className = "plaud-vtt-file-dl";
      dlBtn.dataset.plaudVttDlBtn = "true";
      dlBtn.href = safeVttHref;
      dlBtn.setAttribute("download", filename);
      dlBtn.rel = "noopener noreferrer";
      setButtonIconLabel(dlBtn, SVG.download, t("downloadVtt"));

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
      } else if (lowPath.includes("/api/v1/krisa/files/") && lowPath.endsWith(".pdf")) {
        kind = "pdf";
      } else if (lowPath.includes("/api/v1/krisa/files/") && lowPath.endsWith(".docx")) {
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
          return (
            h.includes("/api/v1/pdf/") ||
            h.includes("/api/v1/docx/") ||
            h.includes("/api/v1/krisa/files/") ||
            h.includes("/api/v1/canvas/")
          );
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
        previewBtn.dataset.plaudDocPreviewBtn = "true";
        previewBtn.title = t("previewPdfTitle");
        setButtonIconLabel(previewBtn, SVG.eye, t("previewBtn"));
        previewBtn.addEventListener("click", (e) => {
          e.preventDefault();
          openPdfPreview(item.rawHref, item.filename);
        });
        actions.appendChild(previewBtn);
      }

      const dlBtn = document.createElement("a");
      dlBtn.className = "plaud-vtt-file-dl";
      dlBtn.dataset.plaudDocDlBtn = "true";
      dlBtn.href = item.rawHref;
      dlBtn.setAttribute("download", item.filename);
      dlBtn.rel = "noopener noreferrer";
      setButtonIconLabel(dlBtn, SVG.download, t("downloadBtn"));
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

    const links = document.querySelectorAll(
      'a[href*="/api/v1/pdf/"], a[href*="/api/v1/docx/"], a[href*="/api/v1/krisa/files/"]'
    );
    const visitedBlocks = new Set();

    links.forEach((a) => {
      if (a.closest("#plaud-a2ui-panel, #plaud-queue-panel, #plaud-gov-overlay, #plaud-gov-panel, .plaud-gov-modal-overlay, [data-redact-preview-modal], [data-no-filecard], pre, code, [data-plaud-vtt-card], [data-plaud-doc-cards]")) {
        return;
      }
      if (!parseDocLinkInfo(a.getAttribute("href") || "")) return;

      const block = resolveDocBlockContainer(a);
      if (!block || visitedBlocks.has(block) || block.closest("#plaud-a2ui-panel, #plaud-queue-panel, #plaud-gov-overlay, #plaud-gov-panel, .plaud-gov-modal-overlay, [data-redact-preview-modal], [data-no-filecard]")) return;
      visitedBlocks.add(block);

      const blockLinks = block.matches("a")
        ? [block]
        : Array.from(
            block.querySelectorAll(
              'a[href*="/api/v1/pdf/"], a[href*="/api/v1/docx/"], a[href*="/api/v1/krisa/files/"]'
            )
          );

      const seenPaths = new Set();
      const docItems = [];
      blockLinks.forEach((linkEl) => {
        if (linkEl.closest("#plaud-a2ui-panel, #plaud-queue-panel, #plaud-gov-overlay, #plaud-gov-panel, .plaud-gov-modal-overlay, [data-redact-preview-modal], [data-no-filecard], pre, code, [data-plaud-vtt-card], [data-plaud-doc-cards]")) {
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
  queuePanel.setAttribute("aria-label", t("aiQueue"));
  document.body.appendChild(queuePanel);

  // Full-Pane RAG Search (Past Meeting References) state & container
  const ragSearchPanel = document.createElement("section");
  ragSearchPanel.id = "plaud-rag-search-panel";
  ragSearchPanel.setAttribute("aria-label", t("ragSearchTitle"));
  document.body.appendChild(ragSearchPanel);

  let isRagSearchOpen = false;
  let ragSearchQuery = "";
  let ragSearchResults = [];
  let ragSearchLoading = false;
  let ragSearchColdStart = false;
  let ragSearchAvailable = true;
  let ragSearchHasSearched = false;
  let ragSearchAbortController = null;
  let ragSearchColdTimer = null;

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
      return typeof t === "function" ? t("almostDone") : "Hampir selesai...";
    }
    const remainingSec = Math.max(0, Math.round(expectedTotalSec - elapsedSec));
    if (!Number.isFinite(remainingSec) || remainingSec > 86400) {
      return "";
    }
    if (remainingSec <= 0) {
      return typeof t === "function" ? t("almostDone") : "Hampir selesai...";
    }
    if (remainingSec < 60) {
      return typeof t === "function" ? t("etaSec", { s: remainingSec }) : `~${remainingSec}s lagi`;
    }
    if (remainingSec < 3600) {
      const mins = Math.floor(remainingSec / 60);
      const secs = remainingSec % 60;
      return typeof t === "function" ? t("etaMinSec", { m: mins, s: secs }) : `~${mins}m ${secs}s lagi`;
    }
    const hrs = Math.floor(remainingSec / 3600);
    const mins = Math.floor((remainingSec % 3600) / 60);
    return typeof t === "function" ? t("etaHourMin", { h: hrs, m: mins }) : `~${hrs}j ${mins}m lagi`;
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
        if (ch.dataset?.plaudQueueBtn === "true" || ch.dataset?.plaudRagSearchBtn === "true") return false;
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
    btn.title = t("aiQueue");
    btn.setAttribute("aria-label", t("aiQueue"));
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
    if (mainEl && !mainEl.closest("#plaud-a2ui-panel, #plaud-queue-panel, #plaud-rag-search-panel")) {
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
        if (isRagSearchOpen) {
          updateRagSearchPanelOffset();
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
      if (sb.id === "plaud-a2ui-panel" || sb.id === "plaud-queue-panel" || sb.id === "plaud-rag-search-panel") return;
      if (sb.closest("#plaud-a2ui-panel, #plaud-queue-panel, #plaud-rag-search-panel")) return;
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
      if (!isQueueOpen && !isRagSearchOpen) return;
      const target = e.target;
      if (!target || typeof target.closest !== "function") return;
      if (target.closest('[data-plaud-queue-btn="true"]') || target.closest('[data-plaud-rag-search-btn="true"]')) return;
      if (target.closest("button, a")) {
        closeQueuePanel();
        closeRagSearchPanel();
      }
    });
  }

  function ensureQueueSidebarButton() {
    let queueBtn = document.querySelector('[data-plaud-queue-btn="true"]');
    if (!queueBtn) {
      const anchor = findMcpRailAnchor();
      if (!anchor) return;
      queueBtn = createQueueRailButton();
      anchor.insertAdjacentElement("afterend", queueBtn);
    }
    bindLeftRailAutoClose(queueBtn);
    updateQueueBadge();
    ensureRagSearchSidebarButton(queueBtn);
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
        showQueueNotice(data.detail || t("requestFailedHttp", { status: resp.status }), "error");
      } else if (data.message) {
        showQueueNotice(data.message, "info");
      }
    } catch {
      showQueueNotice(t("queueServerUnreachable"), "error");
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
  let queueTitleEl = null;
  let queueSubtitleEl = null;
  let queueLiveTxtEl = null;
  let queueGlossaryToggleBtn = null;
  let queueRefreshBtn = null;
  let queueBackBtn = null;
  let isQueueManualRefreshing = false;
  let queueFetchController = null;
  let glossaryCardEl = null;
  let glossaryTitleTxtEl = null;
  let glossarySubEl = null;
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
      glossaryCountEl.textContent = t("glossaryTermsCount", { count: glossaryTerms.length });
    }
    glossaryTagsEl.textContent = "";
    if (!Array.isArray(glossaryTerms) || glossaryTerms.length === 0) {
      const empty = document.createElement("div");
      empty.className = "plaud-glossary-empty";
      empty.textContent = t("glossaryEmpty");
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
      rmBtn.title = t("glossaryRemove");
      rmBtn.setAttribute("aria-label", t("glossaryRemove"));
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
    setGlossaryStatus(t("glossaryLoading"), "muted");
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
      setGlossaryStatus(t("glossaryLoadFailed"), "err");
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
    setGlossaryStatus(t("saving"), "muted");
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
      setGlossaryStatus(t("glossarySaved"), "ok", 2500);
    } catch (err) {
      setGlossaryStatus(err?.message ? t("errorPrefix", { error: err.message }) : t("glossarySaveFailed"), "err");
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

  function syncQueueShellLanguage() {
    queuePanel.setAttribute("aria-label", t("aiQueue"));
    if (queueTitleEl) queueTitleEl.textContent = t("aiQueue");
    if (queueLiveTxtEl) queueLiveTxtEl.textContent = t("liveBadge");
    if (queueGlossaryToggleBtn) {
      queueGlossaryToggleBtn.title = t("glossaryTitle");
      setButtonIconLabel(queueGlossaryToggleBtn, SVG.book, t("glossaryShort"));
    }
    if (queueRefreshBtn) {
      queueRefreshBtn.title = t("refreshQueueTitle");
      queueRefreshBtn.setAttribute("aria-label", t("refreshQueueTitle"));
      setButtonIconLabel(queueRefreshBtn, SVG.refresh, isQueueManualRefreshing ? t("refreshingBtn") : t("refreshBtn"));
    }
    if (queueBackBtn) {
      queueBackBtn.title = t("backToChatTitle");
      setButtonIconLabel(queueBackBtn, SVG.arrowLeft, t("backBtn"));
    }
    if (glossaryTitleTxtEl) glossaryTitleTxtEl.textContent = t("glossaryTitle");
    if (glossarySubEl) glossarySubEl.textContent = t("glossarySubtitle");
    if (glossaryInputEl) {
      glossaryInputEl.placeholder = t("glossaryPlaceholder");
      glossaryInputEl.setAttribute("aria-label", t("glossaryInputAria"));
    }
    if (glossaryAddBtn) setButtonIconLabel(glossaryAddBtn, SVG.plus, t("addBtn"));
    renderGlossaryTags();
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
    queueTitleEl = document.createElement("h2");
    queueTitleEl.className = "plaud-q-title";
    queueTitleEl.textContent = t("aiQueue");
    queueSubtitleEl = document.createElement("div");
    queueSubtitleEl.className = "plaud-q-subtitle";
    queueSubtitleEl.textContent = t("concurrentTasks", { count: 1 });
    titleGroup.append(queueTitleEl, queueSubtitleEl);

    const actions = document.createElement("div");
    actions.className = "plaud-q-actions";

    const livePill = document.createElement("span");
    livePill.className = "plaud-q-live-pill";
    const liveDot = document.createElement("span");
    liveDot.className = "plaud-q-live-dot";
    liveDot.setAttribute("aria-hidden", "true");
    queueLiveTxtEl = document.createElement("span");
    queueLiveTxtEl.textContent = t("liveBadge");
    livePill.append(liveDot, queueLiveTxtEl);

    queueGlossaryToggleBtn = document.createElement("button");
    queueGlossaryToggleBtn.type = "button";
    queueGlossaryToggleBtn.className = "plaud-q-btn";
    queueGlossaryToggleBtn.title = t("glossaryTitle");
    queueGlossaryToggleBtn.setAttribute("aria-expanded", "false");
    setButtonIconLabel(queueGlossaryToggleBtn, SVG.book, t("glossaryShort"));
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
    refreshBtn.title = t("refreshQueueTitle");
    refreshBtn.setAttribute("aria-label", t("refreshQueueTitle"));
    setButtonIconLabel(refreshBtn, SVG.refresh, t("refreshBtn"));
    refreshBtn.addEventListener("click", (e) => {
      e.preventDefault();
      fetchQueueStatus({ manual: true });
    });
    queueRefreshBtn = refreshBtn;

    queueBackBtn = document.createElement("button");
    queueBackBtn.type = "button";
    queueBackBtn.className = "plaud-q-btn plaud-q-btn-primary";
    queueBackBtn.title = t("backToChatTitle");
    setButtonIconLabel(queueBackBtn, SVG.arrowLeft, t("backBtn"));
    queueBackBtn.addEventListener("click", () => {
      closeQueuePanel();
    });

    actions.append(livePill, createLangToggle(), queueGlossaryToggleBtn, refreshBtn, queueBackBtn);
    topbar.append(titleGroup, actions);
    container.appendChild(topbar);

    // Persistent Collapsible Glossary Card (OUTSIDE polled root)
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
    glossaryTitleTxtEl = document.createElement("span");
    glossaryTitleTxtEl.textContent = t("glossaryTitle");
    glossaryCountEl = document.createElement("span");
    glossaryCountEl.className = "plaud-q-count";
    glossaryCountEl.textContent = t("glossaryTermsCount", { count: 0 });
    gTitle.append(gIconWrap, glossaryTitleTxtEl, glossaryCountEl);

    glossaryStatusEl = document.createElement("span");
    glossaryStatusEl.className = "plaud-glossary-status";
    glossaryStatusEl.setAttribute("aria-live", "polite");

    gHead.append(gTitle, glossaryStatusEl);

    glossarySubEl = document.createElement("div");
    glossarySubEl.className = "plaud-glossary-sub";
    glossarySubEl.textContent = t("glossarySubtitle");

    const gForm = document.createElement("div");
    gForm.className = "plaud-glossary-form";

    glossaryInputEl = document.createElement("input");
    glossaryInputEl.type = "text";
    glossaryInputEl.className = "a2ui-input plaud-glossary-input";
    glossaryInputEl.placeholder = t("glossaryPlaceholder");
    glossaryInputEl.setAttribute("aria-label", t("glossaryInputAria"));
    glossaryInputEl.addEventListener("keydown", (e) => {
      if (e.key === "Enter" && !e.isComposing) {
        e.preventDefault();
        submitGlossaryInput();
      }
    });

    glossaryAddBtn = document.createElement("button");
    glossaryAddBtn.type = "button";
    glossaryAddBtn.className = "plaud-q-btn";
    setButtonIconLabel(glossaryAddBtn, SVG.plus, t("addBtn"));
    glossaryAddBtn.addEventListener("click", () => {
      submitGlossaryInput();
    });

    gForm.append(glossaryInputEl, glossaryAddBtn);

    glossaryTagsEl = document.createElement("div");
    glossaryTagsEl.className = "plaud-glossary-tags";

    glossaryCardEl.append(gHead, glossarySubEl, gForm, glossaryTagsEl);
    renderGlossaryTags();
    container.appendChild(glossaryCardEl);

    // Polled Sections Wrapper (refreshed every 3s without touching header or glossary card)
    queuePolledRootEl = document.createElement("div");
    queuePolledRootEl.id = "plaud-queue-polled-root";
    container.appendChild(queuePolledRootEl);

    queuePanel.appendChild(container);
    queueShellBuilt = true;
  }

  function getLocalizedFlowStepText(step) {
    if (!step || typeof step !== "object") return "";
    const enTxt = String(step.en || "").trim();
    const bmTxt = String(step.bm || "").trim();
    return currentLang === "en" ? (enTxt || bmTxt) : (bmTxt || enTxt);
  }

  function createFlowDrawerEl(jobId, flowSteps, isRunning, extraClass = "") {
    const safeSteps = Array.isArray(flowSteps)
      ? flowSteps.filter((s) => s && typeof s === "object" && (s.en || s.bm))
      : [];
    if (safeSteps.length === 0) return null;

    const cleanId = String(jobId || "active");
    let isExpanded = isRunning
      ? !collapsedFlowJobIds.has(cleanId)
      : expandedRecentFlowJobIds.has(cleanId);

    const drawer = document.createElement("div");
    drawer.className = extraClass ? `plaud-flow-drawer ${extraClass}` : "plaud-flow-drawer";

    const toggleBtn = document.createElement("button");
    toggleBtn.type = "button";
    toggleBtn.className = "plaud-flow-toggle";
    toggleBtn.setAttribute("aria-expanded", isExpanded ? "true" : "false");
    toggleBtn.setAttribute("aria-label", t("toggleProcessingSteps"));

    const sparkleSpan = document.createElement("span");
    sparkleSpan.className = isRunning ? "plaud-flow-sparkle is-running" : "plaud-flow-sparkle";
    sparkleSpan.setAttribute("aria-hidden", "true");
    sparkleSpan.innerHTML = SVG.sparkle;

    const labelSpan = document.createElement("span");
    labelSpan.textContent = t("processingSteps");

    const chevronSpan = document.createElement("span");
    chevronSpan.className = "plaud-flow-chevron";
    chevronSpan.setAttribute("aria-hidden", "true");
    chevronSpan.innerHTML = SVG.chevron;

    toggleBtn.append(sparkleSpan, labelSpan, chevronSpan);

    const listEl = document.createElement("div");
    listEl.className = "plaud-flow-list";
    listEl.hidden = !isExpanded;

    const latestIdx = safeSteps.length - 1;
    const latestStep = safeSteps[latestIdx];
    const latestSig = `${safeSteps.length}:${latestStep?.key || ""}:${latestStep?.en || ""}`;
    const prevSig = lastActiveFlowStepByJob.get(cleanId);
    const hasNewActiveStep = Boolean(isRunning && prevSig && prevSig !== latestSig);
    lastActiveFlowStepByJob.set(cleanId, latestSig);

    safeSteps.forEach((step, idx) => {
      const stepEl = document.createElement("div");
      const isLast = idx === latestIdx;
      let cls = "plaud-flow-step";
      if (isLast && isRunning) {
        cls += hasNewActiveStep ? " is-active is-entering" : " is-active";
      } else if (isLast && !isRunning) {
        cls += " is-active";
      }
      stepEl.className = cls;
      stepEl.textContent = getLocalizedFlowStepText(step);
      listEl.appendChild(stepEl);
    });

    toggleBtn.addEventListener("click", () => {
      isExpanded = !isExpanded;
      if (isRunning) {
        if (isExpanded) {
          collapsedFlowJobIds.delete(cleanId);
        } else {
          collapsedFlowJobIds.add(cleanId);
        }
      } else {
        if (isExpanded) {
          expandedRecentFlowJobIds.add(cleanId);
        } else {
          expandedRecentFlowJobIds.delete(cleanId);
        }
      }
      toggleBtn.setAttribute("aria-expanded", isExpanded ? "true" : "false");
      listEl.hidden = !isExpanded;
    });

    drawer.append(toggleBtn, listEl);
    return drawer;
  }

  function updateCanvasFlowHost() {
    if (!canvasFlowHostEl) return;
    canvasFlowHostEl.textContent = "";
    if (!isBusy || busyAction !== "generate_minutes") return;
    const sourceData = lastQueueData || queueStatusData || {};
    const active = sourceData?.active && typeof sourceData.active === "object" ? sourceData.active : null;
    const activeSteps = Array.isArray(active?.flow_steps) && active.flow_steps.length > 0
      ? active.flow_steps
      : [
          {
            key: "minutes_read",
            en: "Reading and indexing meeting transcript",
            bm: "Membaca dan mengindeks transkrip mesyuarat",
          },
        ];
    const flowId = active?.id || (currentJobId ? `canvas-${currentJobId}` : "canvas-minutes");
    const drawer = createFlowDrawerEl(flowId, activeSteps, true, "plaud-flow-drawer-canvas");
    if (drawer) {
      canvasFlowHostEl.appendChild(drawer);
    }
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
      queueSubtitleEl.textContent = t("concurrentTasks", { count: maxConc });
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
      { label: t("metricProcessing"), value: `${active ? 1 : 0}/${maxConc}` },
      { label: t("metricQueued"), value: t("waitingCount", { count: queued.length }) },
      { label: t("metricRecent"), value: t("tasksCount", { count: recent.length }) },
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

    // Section 1: Processing
    const secActive = document.createElement("div");
    secActive.className = "plaud-q-section";
    const activeHead = document.createElement("div");
    activeHead.className = "plaud-q-sec-head";
    const activeLbl = document.createElement("span");
    activeLbl.textContent = t("metricProcessing");
    const activeCnt = document.createElement("span");
    activeCnt.className = "plaud-q-count";
    activeCnt.textContent = `${active ? 1 : 0}/${maxConc}`;
    activeHead.append(activeLbl, activeCnt);
    secActive.appendChild(activeHead);

    if (active) {
      const activeId = String(active.id || "");
      const rawPct = toFiniteQueueNumber(active.progress);
      const pct = Number.isFinite(rawPct) ? Math.max(0, Math.min(100, Math.round(rawPct))) : 0;
      const stageRaw = String(active.stage || "");
      const stageStr = localizeQueueStage(stageRaw, "defaultStageTranscribing");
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
      const fname = String(active.filename || t("defaultDocumentName"));
      const activeCleanName = stripUuidPrefix(fname) || fname;
      fileEl.title = activeCleanName;
      fileEl.textContent = activeCleanName;
      const taskPill = document.createElement("span");
      taskPill.className = "plaud-q-task-pill";
      taskPill.textContent = String(active.task_type || t("defaultTaskType"));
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
      const activeFlowDrawer = createFlowDrawerEl(activeId, active.flow_steps, true);
      if (activeFlowDrawer) {
        main.appendChild(activeFlowDrawer);
      }

      const rowActions = document.createElement("div");
      rowActions.className = "plaud-q-row-actions";
      const cancelBtn = document.createElement("button");
      cancelBtn.type = "button";
      cancelBtn.className = "plaud-q-btn-cancel";
      cancelBtn.title = t("cancelTask");
      cancelBtn.setAttribute("aria-label", t("cancelTask"));
      cancelBtn.disabled = pendingQueueJobIds.has(activeId) || stageRaw === "Dibatalkan" || stageRaw.toLowerCase() === "cancelled";
      setButtonIconLabel(cancelBtn, SVG.x, t("cancel"));
      cancelBtn.addEventListener("click", () => {
        executeQueueControl(activeId, "/cancel", "POST", cancelBtn);
      });
      rowActions.appendChild(cancelBtn);

      row.append(thumb, main, rowActions);
      secActive.appendChild(row);
    } else {
      const empty = document.createElement("div");
      empty.className = "plaud-q-empty";
      empty.textContent = t("noActiveTask");
      secActive.appendChild(empty);
    }
    container.appendChild(secActive);

    // Section 2: In Queue
    const secQueued = document.createElement("div");
    secQueued.className = "plaud-q-section";
    const queuedHead = document.createElement("div");
    queuedHead.className = "plaud-q-sec-head";
    const queuedLbl = document.createElement("span");
    queuedLbl.textContent = t("metricQueued");
    const queuedCnt = document.createElement("span");
    queuedCnt.className = "plaud-q-count";
    queuedCnt.textContent = t("waitingCount", { count: queued.length });
    queuedHead.append(queuedLbl, queuedCnt);
    secQueued.appendChild(queuedHead);

    if (queued.length === 0) {
      const empty = document.createElement("div");
      empty.className = "plaud-q-empty";
      empty.textContent = t("noQueuedTask");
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
        const fname = String(item.filename || t("defaultDocumentName"));
        const queuedCleanName = stripUuidPrefix(fname) || fname;
        fileEl.title = queuedCleanName;
        fileEl.textContent = queuedCleanName;
        const taskPill = document.createElement("span");
        taskPill.className = "plaud-q-task-pill";
        taskPill.textContent = String(item.task_type || t("defaultTaskType"));
        top.append(pos, fileEl, taskPill);

        const submeta = document.createElement("div");
        submeta.className = "plaud-q-submeta";
        const stageEl = document.createElement("span");
        stageEl.textContent = localizeQueueStage(item.stage, "defaultStageWaiting");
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
        cancelBtn.title = t("cancelQueuedTask");
        cancelBtn.setAttribute("aria-label", t("cancelQueuedTask"));
        cancelBtn.disabled = pendingQueueJobIds.has(qId);
        setButtonIconLabel(cancelBtn, SVG.x, t("cancel"));
        cancelBtn.addEventListener("click", () => {
          executeQueueControl(qId, "/cancel", "POST", cancelBtn);
        });
        rowActions.appendChild(cancelBtn);

        row.append(thumb, main, rowActions);
        secQueued.appendChild(row);
      });
    }
    container.appendChild(secQueued);

    // Section 3: Recently Completed (with persistent status filter pills & direct completed actions)
    const secRecent = document.createElement("div");
    secRecent.className = "plaud-q-section";
    const recentHead = document.createElement("div");
    recentHead.className = "plaud-q-sec-head";
    const recentLbl = document.createElement("span");
    recentLbl.textContent = t("metricRecent");

    const completedCount = recent.filter((r) => r?.status === "completed").length;
    const failedCount = recent.filter((r) => r?.status === "failed" || r?.status === "cancelled").length;

    const filterGroup = document.createElement("div");
    filterGroup.className = "plaud-q-filter-group";
    filterGroup.setAttribute("role", "tablist");
    filterGroup.setAttribute("aria-label", t("filterRecentAria"));
    [
      { key: "all", label: t("filterAll", { count: recent.length }) },
      { key: "completed", label: t("filterCompleted", { count: completedCount }) },
      { key: "failed", label: t("filterFailed", { count: failedCount }) },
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
          ? t("noCompletedRecords")
          : (queueRecentFilter === "failed" ? t("noFailedRecords") : t("noRecentRecords"));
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
        const fname = String(primaryOutName || item.filename || t("defaultDocumentName"));
        const cleanDisplayName = stripUuidPrefix(fname) || fname;
        fileEl.title = cleanDisplayName;
        fileEl.textContent = cleanDisplayName;
        const taskPill = document.createElement("span");
        taskPill.className = "plaud-q-task-pill";
        taskPill.textContent = String(item.task_type || t("defaultTaskType"));
        top.append(fileEl, taskPill);

        const submeta = document.createElement("div");
        submeta.className = "plaud-q-submeta";
        const statusVal = String(item.status || "");
        const pill = document.createElement("span");
        if (statusVal === "completed") {
          pill.className = "plaud-q-pill plaud-q-pill-ok";
          pill.textContent = t("statusCompleted");
        } else if (statusVal === "cancelled") {
          pill.className = "plaud-q-pill plaud-q-pill-cancelled";
          pill.textContent = t("statusCancelled");
        } else {
          pill.className = "plaud-q-pill plaud-q-pill-err";
          pill.textContent = t("statusFailed");
        }

        const durEl = document.createElement("span");
        durEl.textContent = fmtQueueDuration(item.duration_seconds);
        submeta.append(pill, durEl);

        main.append(top, submeta);
        const recentFlowDrawer = createFlowDrawerEl(rId, item.flow_steps, false);
        if (recentFlowDrawer) {
          main.appendChild(recentFlowDrawer);
        }

        const rowActions = document.createElement("div");
        rowActions.className = "plaud-q-row-actions";

        if (statusVal === "completed") {
          const canvasId = String(outputs.canvas_job_id || "").trim();

          if (/^[a-zA-Z0-9_-]{6,36}$/.test(canvasId)) {
            const reviewBtn = document.createElement("button");
            reviewBtn.type = "button";
            reviewBtn.className = "plaud-q-btn";
            reviewBtn.title = t("reviewTranscriptTitle");
            reviewBtn.setAttribute("aria-label", t("reviewTranscriptTitle"));
            setButtonIconLabel(reviewBtn, SVG.panelRight, t("reviewBtn"));
            reviewBtn.addEventListener("click", () => {
              if (currentJobId && currentJobId !== canvasId && hasUnsavedChanges) {
                const confirmDiscard = window.confirm(t("confirmSwitchUnsaved"));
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
            vttDlLink.title = t("downloadVttTitle");
            vttDlLink.setAttribute("aria-label", t("downloadVttTitle"));
            vttDlLink.innerHTML = SVG.download;
            rowActions.appendChild(vttDlLink);
          }

          if (resolvedPdfUrl) {
            const pdfDlName = extractFilenameFromResolvedUrl(resolvedPdfUrl, "minit_mesyuarat.pdf");
            const previewPdfBtn = document.createElement("button");
            previewPdfBtn.type = "button";
            previewPdfBtn.className = "plaud-q-btn";
            previewPdfBtn.title = t("previewFileTitle", { filename: pdfDlName });
            previewPdfBtn.setAttribute("aria-label", t("previewPdfTitle"));
            setButtonIconLabel(previewPdfBtn, SVG.eye, t("previewBtn"));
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
            pdfDlLink.title = t("downloadPdfTitle");
            pdfDlLink.setAttribute("aria-label", t("downloadPdfTitle"));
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
            docxDlLink.title = t("downloadDocxTitle");
            docxDlLink.setAttribute("aria-label", t("downloadDocxTitle"));
            docxDlLink.innerHTML = SVG.fileText;
            rowActions.appendChild(docxDlLink);
          }
        }

        if ((statusVal === "failed" || statusVal === "cancelled") && item.can_retry === true) {
          const retryBtn = document.createElement("button");
          retryBtn.type = "button";
          retryBtn.className = "plaud-q-btn";
          retryBtn.title = t("retryTaskTitle");
          retryBtn.setAttribute("aria-label", t("retryTaskTitle"));
          retryBtn.disabled = isPending;
          setButtonIconLabel(retryBtn, SVG.refresh, t("retryBtn"));
          retryBtn.addEventListener("click", () => {
            executeQueueControl(rId, "/retry", "POST", retryBtn);
          });
          rowActions.appendChild(retryBtn);
        }

        const delBtn = document.createElement("button");
        delBtn.type = "button";
        delBtn.className = "a2ui-btn-danger";
        delBtn.title = t("deleteRecordTitle");
        delBtn.setAttribute("aria-label", t("deleteRecordTitle"));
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
    if (isRagSearchOpen) {
      updateRagSearchPanelOffset();
    }
  });

  document.addEventListener("keydown", (e) => {
    if (e.key !== "Escape" || e.defaultPrevented) return;
    // 1. Let RSI Kamus 2-step delete cancel take precedence over closing the drawer
    if (isRsiKamusOpen) {
      if (rsiPendingDeleteKey && !rsiDeletingKey) {
        e.preventDefault();
        e.stopImmediatePropagation();
        clearRsiPendingDelete(true);
        return;
      }
      e.preventDefault();
      closeRsiKamusDrawer();
      return;
    }
    // 2. Close any open inline timestamp editor bar inside A2UI Transcript Editor first
    const openTsBar = panel ? panel.querySelector(".a2ui-ts-inline-bar.open") : null;
    if (openTsBar) {
      openTsBar.classList.remove("open");
      openTsBar.textContent = "";
      e.preventDefault();
      return;
    }
    if (isRagRefOpen) {
      e.preventDefault();
      closeRagRefPanel();
      return;
    }
    if (isQueueOpen) {
      e.preventDefault();
      closeQueuePanel();
      return;
    }
    if (isRagSearchOpen) {
      e.preventDefault();
      closeRagSearchPanel();
      return;
    }
    if (isOpen) {
      e.preventDefault();
      closePanel();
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
        setButtonIconLabel(queueRefreshBtn, SVG.refresh, t("refreshingBtn"));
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
          showQueueNotice(t("queueRefreshFailedHttp", { status: resp.status }), "error");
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
        cacheFlowStepsFromQueueData(data);
        updateQueueBadge();
        if (isQueueOpen) {
          renderQueuePanel();
        }
        if (isOpen && activePanelView === "vtt" && isBusy && busyAction === "generate_minutes") {
          updateCanvasFlowHost();
        }
        updateInlineChatFlows();
      }
    } catch (err) {
      if (manual && err?.name !== "AbortError") {
        showQueueNotice(t("queueServerUnreachable"), "error");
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
          setButtonIconLabel(queueRefreshBtn, SVG.refresh, t("refreshBtn"));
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
    const intervalMs = (isQueueOpen || (isBusy && busyAction === "generate_minutes") || hasActiveInlineFlow()) ? 2000 : 10000;
    queuePollTimer = setTimeout(async () => {
      await fetchQueueStatus();
      scheduleQueuePoll();
    }, intervalMs);
  }

  function toggleQueuePanel() {
    isQueueOpen = !isQueueOpen;
    if (isQueueOpen) {
      if (isOpen) closePanel();
      closeRagSearchPanel();
    }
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

  function applyLanguageToAllViews() {
    syncAllLangToggles();
    refreshAudioWaveformLabels();
    syncPdfPreviewLanguage();

    const railBtn = document.querySelector('[data-plaud-queue-btn="true"]');
    if (railBtn) {
      railBtn.title = t("aiQueue");
      railBtn.setAttribute("aria-label", t("aiQueue"));
    }

    const ragRailBtn = document.querySelector('[data-plaud-rag-search-btn="true"]');
    if (ragRailBtn) {
      ragRailBtn.title = t("ragSearchRailTooltip");
      ragRailBtn.setAttribute("aria-label", t("ragSearchRailTooltip"));
    }

    if (queueShellBuilt) {
      syncQueueShellLanguage();
    }
    if (isQueueOpen) {
      renderQueuePanel();
    }
    if (isRagSearchOpen) {
      renderRagSearchPanel();
    }
    if (isOpen && activePanelView === "vtt" && currentSurface) {
      renderPanelPreserveScroll();
    }

    // Update chat-embedded VTT preview headers & download cards in-place
    document.querySelectorAll('[data-plaud-i18n="transcriptPreview"]').forEach((el) => {
      el.textContent = t("transcriptPreview");
    });
    document.querySelectorAll('[data-plaud-open-canvas-btn="true"]').forEach((btn) => {
      setButtonIconLabel(btn, SVG.panelRight, t("reviewTranscript"));
    });
    document.querySelectorAll('[data-plaud-vtt-dl-btn="true"]').forEach((btn) => {
      setButtonIconLabel(btn, SVG.download, t("downloadVtt"));
    });
    document.querySelectorAll('[data-plaud-doc-preview-btn="true"]').forEach((btn) => {
      btn.title = t("previewPdfTitle");
      setButtonIconLabel(btn, SVG.eye, t("previewBtn"));
    });
    document.querySelectorAll('[data-plaud-doc-dl-btn="true"]').forEach((btn) => {
      setButtonIconLabel(btn, SVG.download, t("downloadBtn"));
    });
    document.querySelectorAll("[data-plaud-action-kind]").forEach((el) => {
      if (el.dataset.plaudInlineFlow === "true") return;
      const kind = el.dataset.plaudActionKind || "";
      const isRunning = el.dataset.plaudActionRunning === "1";
      const label = getInlineActionLabel(kind, isRunning);
      if (!label) return;
      const walker = document.createTreeWalker(el, NodeFilter.SHOW_TEXT);
      let node = walker.nextNode();
      while (node) {
        if ((node.nodeValue || "").trim()) {
          node.nodeValue = label;
          break;
        }
        node = walker.nextNode();
      }
    });
    updateInlineChatFlows();
  }

  const INLINE_ACTION_RE = /\b(process_meeting_file|transcribe_audio_to_vtt|list_meeting_files|generate_with_template|generate_minutes_with_selected_template|krisa_mcp|generate_krisa_from_attachment|read_recent_attachment|list_krisa_templates|init_krisa_doc|fill_krisa_sections|add_heading|add_paragraph|clone_and_fill_table|clone_and_insert_figure|validate_krisa_doc|export_krisa_doc)(?:_action[a-zA-Z0-9_-]*)?\b/i;
  const INLINE_RUNNING_RE = /\b(running|calling|executing|pending|processing)\b/i;
  const INLINE_ERROR_RE = /\b(error|failed|blocked|gagal|disekat)\b/i;
  const INLINE_DONE_RE = /\b(used|finished|completed|called|done|ran)\b/i;
  const krisaTurnTelemetry = new WeakMap();

  const KRISA_TOOL_STEP_MAP = {
    generate_krisa_from_attachment: {
      key: "krisa_express",
      en: "Generating grounded KRISA document from attachment",
      bm: "Menjana dokumen KRISA berasaskan fail lampiran",
    },
    read_recent_attachment: {
      key: "krisa_read",
      en: "Reading attached source file",
      bm: "Membaca fail sumber yang dilampirkan",
    },
    list_krisa_templates: {
      key: "krisa_init",
      en: "Loading KRISA template structure and metadata",
      bm: "Memuatkan struktur dan metadata templat KRISA",
    },
    init_krisa_doc: {
      key: "krisa_init",
      en: "Loading KRISA template structure and metadata",
      bm: "Memuatkan struktur dan metadata templat KRISA",
    },
    fill_krisa_sections: {
      key: "krisa_draft",
      en: "Drafting document sections",
      bm: "Mendraf seksyen dokumen",
    },
    add_heading: {
      key: "krisa_draft",
      en: "Drafting document sections",
      bm: "Mendraf seksyen dokumen",
    },
    add_paragraph: {
      key: "krisa_draft",
      en: "Drafting document sections",
      bm: "Mendraf seksyen dokumen",
    },
    clone_and_fill_table: {
      key: "krisa_draft",
      en: "Drafting document sections",
      bm: "Mendraf seksyen dokumen",
    },
    clone_and_insert_figure: {
      key: "krisa_draft",
      en: "Drafting document sections",
      bm: "Mendraf seksyen dokumen",
    },
    validate_krisa_doc: {
      key: "krisa_validate",
      en: "Validating JDN structure and DBP compliance",
      bm: "Mengesahkan struktur JDN dan pematuhan DBP",
    },
    export_krisa_doc: {
      key: "krisa_export",
      en: "Exporting official Word (.docx) document",
      bm: "Mengeksport dokumen rasmi Word (.docx)",
    },
  };

  function getOrCreateKrisaTurnState(turnEl) {
    if (!turnEl) return null;
    let st = krisaTurnTelemetry.get(turnEl);
    if (!st) {
      st = {
        stepsByKey: new Map(),
        order: [],
        exportDone: false,
        primaryTextNode: null,
        primaryEl: null,
      };
      krisaTurnTelemetry.set(turnEl, st);
    }
    return st;
  }

  function recordObservedKrisaTool(turnEl, rawText, isRunning) {
    const st = getOrCreateKrisaTurnState(turnEl);
    if (!st) return;
    const m = String(rawText || "").match(INLINE_ACTION_RE);
    const toolName = m ? m[1].toLowerCase() : "";
    const stepState = INLINE_ERROR_RE.test(rawText)
      ? "error"
      : isRunning
      ? "running"
      : "done";

    const def = KRISA_TOOL_STEP_MAP[toolName];
    if (def) {
      if (!st.stepsByKey.has(def.key)) {
        st.order.push(def.key);
      }
      st.stepsByKey.set(def.key, {
        key: def.key,
        en: def.en,
        bm: def.bm,
        state: stepState,
      });
      if ((toolName === "export_krisa_doc" || toolName === "generate_krisa_from_attachment") && stepState === "done") {
        st.exportDone = true;
      }
    } else if (toolName === "krisa_mcp" && st.order.length === 0) {
      // Generic server-level label observed before specific tool name appears
      st.order.push("krisa_init");
      st.stepsByKey.set("krisa_init", {
        key: "krisa_init",
        en: "Loading KRISA template structure and metadata",
        bm: "Memuatkan struktur dan metadata templat KRISA",
        state: stepState,
      });
    }
  }

  function isTurnCurrentlyStreaming(turnEl) {
    if (!turnEl) return false;
    // Check if any spinner exists inside this turn outside our own drawer
    const spinners = turnEl.querySelectorAll(".animate-spin, [aria-busy='true']");
    for (let i = 0; i < spinners.length; i++) {
      if (!spinners[i].closest('[data-plaud-inline-flow="true"]')) return true;
    }
    // Check if LibreChat's Stop button is active AND this is the latest assistant message turn
    const stopBtn = document.querySelector(
      'button[data-testid="stop-button"], button[aria-label*="stop generating" i]'
    );
    if (!stopBtn) return false;
    const chatMain = document.querySelector("main");
    if (!chatMain) return false;
    const allTurns = chatMain.querySelectorAll('.message-render, [data-message-id], [data-testid="message-item"], article');
    if (allTurns.length > 0 && allTurns[allTurns.length - 1] === turnEl) {
      return true;
    }
    return false;
  }

  function resolveDynamicKrisaTurnState(hostEl) {
    const turnEl = getMessageTurnContainer(hostEl);
    const st = turnEl ? krisaTurnTelemetry.get(turnEl) : null;
    const hasDocxLink = Boolean(
      turnEl && turnEl.querySelector('a[href*="/api/v1/krisa/files/"][href*=".docx" i]')
    );
    const streaming = isTurnCurrentlyStreaming(turnEl);

    const steps = [];
    let anyStepRunning = false;
    if (st && st.order.length > 0) {
      st.order.forEach((k) => {
        const entry = st.stepsByKey.get(k);
        if (!entry) return;
        if (entry.state === "running") anyStepRunning = true;
        steps.push({ key: entry.key, en: entry.en, bm: entry.bm, state: entry.state });
      });
    } else {
      steps.push({
        key: "krisa_init",
        en: "Loading KRISA template structure and metadata",
        bm: "Memuatkan struktur dan metadata templat KRISA",
        state: streaming ? "running" : "done",
      });
    }

    const exportDone = Boolean((st && st.exportDone) || hasDocxLink);
    const isRunning = Boolean(anyStepRunning || (streaming && !exportDone));

    // Strict Completion Rule: NEVER append ready step until export_krisa_doc completed or .docx link rendered
    if (exportDone && !isRunning) {
      if (!steps.some((s) => s.key === "krisa_export")) {
        steps.push({
          key: "krisa_export",
          en: "Exporting official Word (.docx) document",
          bm: "Mengeksport dokumen rasmi Word (.docx)",
          state: "done",
        });
      }
      steps.push({
        key: "krisa_done",
        en: "KRISA Word (.docx) document is ready",
        bm: "Dokumen rasmi Word (.docx) KRISA telah siap",
        state: "done",
      });
    }

    // Keep primary turn header label in sync with live running vs completed state
    if (st && st.primaryTextNode && st.primaryTextNode.isConnected) {
      const nextHeader = getInlineActionLabel("krisa_doc", isRunning);
      if (nextHeader && st.primaryTextNode.nodeValue !== nextHeader) {
        st.primaryTextNode.nodeValue = nextHeader;
      }
    }

    return { steps, isRunning, exportDone };
  }
  const CONVO_SUMMARIZED_RE = /^\s*conversation\s+summarized\s*$/i;
  const FLOW_CACHE_STORAGE_KEY = "plaud_flow_steps_cache_v1";
  const FLOW_CACHE_MAX_JOBS = 30;
  let inlineFlowCounter = 0;
  let isScanningCanvasDom = false;

  function loadFlowStepsCache() {
    try {
      const raw = window.localStorage.getItem(FLOW_CACHE_STORAGE_KEY);
      if (!raw) return [];
      const parsed = JSON.parse(raw);
      return Array.isArray(parsed) ? parsed.filter((x) => x && typeof x === "object" && x.id && Array.isArray(x.flow_steps)) : [];
    } catch {
      return [];
    }
  }

  let flowStepsCache = loadFlowStepsCache();

  function inferKindFromTaskType(taskType) {
    const s = String(taskType || "").toLowerCase();
    if (s.includes("vtt") || s.includes("audio")) return "transcribe_vtt";
    if (s.includes("minit") || s.includes("minute")) return "process_meeting";
    return "";
  }

  function cacheFlowStepsFromQueueData(data) {
    if (!data || typeof data !== "object") return;
    const candidates = [];
    if (data.active && typeof data.active === "object") {
      candidates.push(data.active);
    }
    if (Array.isArray(data.recent)) {
      data.recent.forEach((r) => {
        if (r && typeof r === "object") candidates.push(r);
      });
    }
    let changed = false;
    candidates.forEach((job) => {
      const jid = String(job.id || job.job_id || "").trim();
      const steps = Array.isArray(job.flow_steps) ? job.flow_steps.filter((s) => s && (s.en || s.bm)) : [];
      if (!jid || steps.length === 0) return;
      const outputs = job.outputs && typeof job.outputs === "object" ? job.outputs : {};
      const entry = {
        id: jid,
        kind: inferKindFromTaskType(job.task_type),
        filename: String(job.filename || ""),
        outputs: {
          canvas_job_id: String(outputs.canvas_job_id || ""),
          vtt_url: String(outputs.vtt_url || ""),
          pdf_url: String(outputs.pdf_url || ""),
          docx_url: String(outputs.docx_url || ""),
        },
        flow_steps: steps.slice(-40),
        ts: Date.now(),
      };
      const existingIdx = flowStepsCache.findIndex((c) => c.id === jid);
      if (existingIdx >= 0) {
        if (flowStepsCache[existingIdx].flow_steps.length !== entry.flow_steps.length ||
            flowStepsCache[existingIdx].outputs?.pdf_url !== entry.outputs.pdf_url ||
            flowStepsCache[existingIdx].outputs?.vtt_url !== entry.outputs.vtt_url) {
          flowStepsCache.splice(existingIdx, 1);
          flowStepsCache.unshift(entry);
          changed = true;
        }
      } else {
        flowStepsCache.unshift(entry);
        changed = true;
      }
    });
    if (flowStepsCache.length > FLOW_CACHE_MAX_JOBS) {
      flowStepsCache = flowStepsCache.slice(0, FLOW_CACHE_MAX_JOBS);
      changed = true;
    }
    if (changed) {
      try {
        window.localStorage.setItem(FLOW_CACHE_STORAGE_KEY, JSON.stringify(flowStepsCache));
      } catch {}
    }
  }

  function detectInlineActionKind(rawText) {
    const m = String(rawText || "").match(INLINE_ACTION_RE);
    if (!m) return "";
    const matched = m[1].toLowerCase();
    if (
      matched === "process_meeting_file" ||
      matched === "generate_with_template" ||
      matched === "generate_minutes_with_selected_template"
    ) {
      return "process_meeting";
    }
    if (matched === "transcribe_audio_to_vtt") return "transcribe_vtt";
    if (matched === "list_meeting_files") return "list_files";
    if (
      matched === "krisa_mcp" ||
      matched === "generate_krisa_from_attachment" ||
      matched === "read_recent_attachment" ||
      matched === "list_krisa_templates" ||
      matched === "init_krisa_doc" ||
      matched === "fill_krisa_sections" ||
      matched === "add_heading" ||
      matched === "add_paragraph" ||
      matched === "clone_and_fill_table" ||
      matched === "clone_and_insert_figure" ||
      matched === "validate_krisa_doc" ||
      matched === "export_krisa_doc"
    ) {
      return "krisa_doc";
    }
    return "";
  }

  function getInlineActionLabel(kind, isRunning) {
    if (kind === "process_meeting") {
      return isRunning ? t("inlineActionProcessMeetingRunning") : t("inlineActionProcessMeetingDone");
    }
    if (kind === "transcribe_vtt") {
      return isRunning ? t("inlineActionTranscribeVttRunning") : t("inlineActionTranscribeVttDone");
    }
    if (kind === "list_files") {
      return isRunning ? t("inlineActionListFilesRunning") : t("inlineActionListFilesDone");
    }
    if (kind === "krisa_doc") {
      return isRunning ? t("inlineActionKrisaDocRunning") : t("inlineActionKrisaDocDone");
    }
    return "";
  }

  function getInlineActionFallbackSteps(kind, isRunning = true) {
    if (kind === "krisa_doc") {
      return [
        {
          key: "krisa_init",
          en: "Loading KRISA template structure and metadata",
          bm: "Memuatkan struktur dan metadata templat KRISA",
        },
      ];
    }
    if (kind === "transcribe_vtt") {
      return [
        isRunning
          ? {
              key: "asr_upload",
              en: "Preparing audio file for transcription",
              bm: "Menyediakan fail audio untuk transkripsi",
            }
          : {
              key: "vtt_done",
              en: "Transcript ready to view and edit",
              bm: "Transkrip sedia untuk disemak dan disunting",
            },
      ];
    }
    if (kind === "process_meeting") {
      return [
        isRunning
          ? {
              key: "minutes_read",
              en: "Reading and indexing meeting transcript",
              bm: "Membaca dan mengindeks transkrip mesyuarat",
            }
          : {
              key: "minutes_done",
              en: "Meeting minutes PDF and Word files are ready",
              bm: "Fail PDF dan Word minit mesyuarat telah siap",
            },
      ];
    }
    return [
      {
        key: "list_files",
        en: isRunning ? "Checking uploaded meeting files" : "Checked uploaded meeting files",
        bm: isRunning ? "Menyemak fail mesyuarat yang dimuat naik" : "Fail mesyuarat telah disemak",
      },
    ];
  }

  function resolveCompletedFlowJob(kind, hostEl) {
    if (kind === "list_files") {
      return {
        id: hostEl?.dataset?.plaudInlineId || "list-files-done",
        flow_steps: getInlineActionFallbackSteps("list_files", false),
      };
    }
    if (kind === "krisa_doc") {
      const dyn = resolveDynamicKrisaTurnState(hostEl);
      return {
        id: hostEl?.dataset?.plaudInlineId || "krisa-doc-live",
        flow_steps: dyn.steps,
      };
    }

    const sourceData = lastQueueData || queueStatusData || {};
    const recent = Array.isArray(sourceData?.recent) ? sourceData.recent : [];
    const pool = [];
    const seen = new Set();
    recent.forEach((r) => {
      const id = String(r?.id || r?.job_id || "");
      if (id && !seen.has(id) && Array.isArray(r?.flow_steps) && r.flow_steps.length > 0) {
        seen.add(id);
        pool.push({
          id,
          kind: inferKindFromTaskType(r.task_type),
          filename: String(r.filename || ""),
          outputs: r.outputs || {},
          flow_steps: r.flow_steps,
        });
      }
    });
    flowStepsCache.forEach((c) => {
      if (c?.id && !seen.has(c.id) && Array.isArray(c.flow_steps) && c.flow_steps.length > 0) {
        seen.add(c.id);
        pool.push(c);
      }
    });

    if (pool.length === 0) return null;

    const msgScope = hostEl
      ? (hostEl.closest("article, [data-testid*='message'], .message-render") || hostEl.parentElement)
      : null;
    const scopeText = msgScope ? String(msgScope.textContent || "") : "";
    const scopeHrefs = msgScope
      ? Array.from(msgScope.querySelectorAll("a[href]")).map((a) => String(a.getAttribute("href") || "")).join(" ")
      : "";
    const combinedScope = `${scopeText} ${scopeHrefs}`;

    // 1. Exact job_id / canvas_job_id / output filename match within the same message
    for (const item of pool) {
      if (item.id && combinedScope.includes(item.id)) return item;
      const cid = String(item.outputs?.canvas_job_id || "");
      if (cid && combinedScope.includes(cid)) return item;
      const pdfUrl = String(item.outputs?.pdf_url || "");
      const vttUrl = String(item.outputs?.vtt_url || "");
      const pdfBase = pdfUrl ? pdfUrl.split("/").pop() : "";
      const vttBase = vttUrl ? vttUrl.split("/").pop() : "";
      if (pdfBase && combinedScope.includes(pdfBase)) return item;
      if (vttBase && combinedScope.includes(vttBase)) return item;
    }

    // 2. Latest matching job by action kind
    const byKind = pool.find((item) => !item.kind || item.kind === kind);
    return byKind || pool[0];
  }

  function getMessageTurnContainer(el) {
    if (!el || typeof el.closest !== "function") return null;
    const explicitTurn = el.closest(
      '.message-render, [data-message-id], [data-testid="message-item"], article'
    );
    if (explicitTurn) return explicitTurn;

    // Fallback: walk up to the outermost single-turn container before the chat feed/scroll container
    let cur = el.parentElement;
    let best = null;
    while (cur && cur !== document.body && cur !== document.documentElement) {
      const tag = cur.tagName;
      if (tag === "MAIN" || cur.getAttribute("role") === "log") break;
      const parent = cur.parentElement;
      if (!parent || parent === document.body || parent === document.documentElement) break;

      // Stop if `cur` already spans multiple distinct message turns
      const multiTurns = cur.querySelectorAll(
        '.message-render, [data-message-id], [data-testid="message-item"], article'
      );
      if (multiTurns.length > 1) break;

      // If parent is a scrollable chat list or contains multiple sibling turns/groups, `cur` is the turn wrapper
      let isScrollParent = false;
      try {
        const pStyle = window.getComputedStyle(parent);
        isScrollParent = pStyle.overflowY === "auto" || pStyle.overflowY === "scroll";
      } catch {}
      if (isScrollParent || parent.tagName === "MAIN" || parent.getAttribute("role") === "log") {
        best = cur;
        break;
      }
      best = cur;
      cur = parent;
    }
    return best || el.closest(".group") || null;
  }

  function isValidToolAnchorBlock(el) {
    if (!el || el.nodeType !== 1) return false;
    if (el.dataset && el.dataset.plaudFlowAnchor === "1") return true;
    if (
      typeof el.matches === "function" &&
      el.matches('[data-testid="activity-phase-card"], [data-fold-root], [data-testid="tool-call"], .tool-call-expand')
    ) {
      return true;
    }
    return false;
  }

  function findOutermostToolCallBlock(el, msgTurn) {
    if (!el) return null;

    // 1. Prefer LibreChat's outermost fold/phase card root (never an inner button, flex-row header, or 0fr panel)
    let outermostFold = null;
    let cur = el;
    while (cur && cur !== msgTurn && cur !== document.body && cur !== document.documentElement) {
      if (
        cur.nodeType === 1 &&
        typeof cur.matches === "function" &&
        cur.matches('[data-testid="activity-phase-card"], [data-fold-root]')
      ) {
        outermostFold = cur;
      }
      cur = cur.parentElement;
    }
    if (outermostFold) return outermostFold;

    // 2. Single tool call rendered directly in ContentParts:
    //    `[data-testid="tool-call"]` has fixed `h-5` (20px) + `.progress-text-wrapper` (`h-5`) + `.progress-text-content` (`absolute`).
    //    Always anchor OUTSIDE `[data-testid="tool-call"]` (after its adjacent `.tool-call-expand` sibling if present)
    //    so `.plaud-inline-flow-host` sits in the normal vertical ContentParts stack right before `<div data-message-text>`.
    const toolCallRow = typeof el.closest === "function" ? el.closest('[data-testid="tool-call"]') : null;
    if (toolCallRow && toolCallRow !== msgTurn) {
      const nextSib = toolCallRow.nextElementSibling;
      if (nextSib && nextSib.classList && nextSib.classList.contains("tool-call-expand")) {
        return nextSib;
      }
      return toolCallRow;
    }

    // 3. Fallback: walk up past inline elements, buttons, absolute wrappers, fixed-height (h-5) rows,
    //    horizontal flex-row headers, and collapsing panels until reaching the vertical content stack.
    const INLINE_TAGS = new Set(["BUTTON", "SPAN", "A", "STRONG", "EM", "SMALL", "SVG", "PATH", "B", "I", "LABEL"]);
    let candidate = el.nodeType === 1 ? el : el.parentElement;
    while (candidate && candidate !== msgTurn && candidate !== document.body) {
      const parent = candidate.parentElement;
      if (!parent || parent === msgTurn || parent === document.body) break;
      const isInlineTag = INLINE_TAGS.has(candidate.tagName);
      let selfAbsolute = false;
      let parentConstrained = false;
      try {
        const cStyle = window.getComputedStyle(candidate);
        selfAbsolute = cStyle.position === "absolute" || cStyle.position === "fixed";
        const pStyle = window.getComputedStyle(parent);
        const isFlexRow =
          (pStyle.display === "flex" || pStyle.display === "inline-flex") &&
          (!pStyle.flexDirection || pStyle.flexDirection.startsWith("row"));
        const isPosOverlay = pStyle.position === "absolute" || pStyle.position === "fixed";
        const isCollapsedGrid = pStyle.display === "grid" && String(pStyle.gridTemplateRows || "").startsWith("0");
        const isOverflowHidden = pStyle.overflow === "hidden" || pStyle.overflowY === "hidden";
        const parentFixedShortHeight =
          parent.classList.contains("h-5") ||
          parent.classList.contains("progress-text-wrapper") ||
          (pStyle.height && pStyle.height !== "auto" && parseFloat(pStyle.height) > 0 && parseFloat(pStyle.height) <= 44);
        parentConstrained = isFlexRow || isPosOverlay || isCollapsedGrid || isOverflowHidden || parentFixedShortHeight;
      } catch {}
      const parentIsCollapsible =
        typeof parent.matches === "function" &&
        parent.matches('[data-testid="activity-phase-panel"], [data-testid="tool-call-group-panel"], [data-fold-panel]');

      if (isInlineTag || selfAbsolute || parentConstrained || parentIsCollapsible) {
        candidate = parent;
        continue;
      }
      break;
    }
    return candidate && candidate !== msgTurn ? candidate : null;
  }

  function deduplicateInlineFlowHosts() {
    const allHosts = Array.from(document.querySelectorAll('[data-plaud-inline-flow="true"]'));
    if (!allHosts.length) return;
    const seenByTurn = new Map();
    allHosts.forEach((host) => {
      // Remove any orphaned host not directly anchored after a valid top tool-call block
      const prev = host.previousElementSibling;
      if (!isValidToolAnchorBlock(prev)) {
        host.remove();
        return;
      }
      const turn = getMessageTurnContainer(host);
      if (!turn) return;
      if (seenByTurn.has(turn)) {
        host.remove();
      } else {
        seenByTurn.set(turn, host);
      }
    });
  }

  function hasActiveInlineFlow() {
    return Boolean(document.querySelector('[data-plaud-inline-flow="true"][data-plaud-action-running="1"]'));
  }

  function updateInlineChatFlows() {
    deduplicateInlineFlowHosts();
    const hosts = document.querySelectorAll('[data-plaud-inline-flow="true"]');
    if (!hosts.length) return;
    const sourceData = lastQueueData || queueStatusData || {};
    const active = sourceData?.active && typeof sourceData.active === "object" ? sourceData.active : null;
    const recent = Array.isArray(sourceData?.recent) ? sourceData.recent : [];

    hosts.forEach((host) => {
      const kind = host.dataset.plaudActionKind || "process_meeting";
      const inlineId = host.dataset.plaudInlineId || "inline-flow";
      let isRowRunning = host.dataset.plaudActionRunning === "1";
      let boundJobId = host.dataset.plaudFlowJobId || "";

      if (!boundJobId && isRowRunning && active && active.id) {
        boundJobId = String(active.id);
        host.dataset.plaudFlowJobId = boundJobId;
      }

      let renderId = boundJobId || inlineId;
      let renderSteps = null;
      let renderRunning = isRowRunning;

      if (kind === "krisa_doc") {
        const dyn = resolveDynamicKrisaTurnState(host);
        renderSteps = dyn.steps;
        renderRunning = dyn.isRunning;
        host.dataset.plaudActionRunning = dyn.isRunning ? "1" : "0";
      } else if (boundJobId && active && String(active.id) === boundJobId) {
        renderSteps = Array.isArray(active.flow_steps) && active.flow_steps.length > 0
          ? active.flow_steps
          : getInlineActionFallbackSteps(kind, true);
        renderRunning = true;
      } else if (boundJobId) {
        const rec = recent.find((r) => r && String(r.id || "") === boundJobId)
          || flowStepsCache.find((c) => c && String(c.id || "") === boundJobId);
        if (rec && Array.isArray(rec.flow_steps) && rec.flow_steps.length > 0) {
          host.dataset.plaudActionRunning = "0";
          renderSteps = rec.flow_steps;
          renderRunning = false;
        }
      }

      if (!renderSteps && !isRowRunning) {
        const matched = resolveCompletedFlowJob(kind, host);
        if (matched && Array.isArray(matched.flow_steps) && matched.flow_steps.length > 0) {
          renderId = String(matched.id || inlineId);
          host.dataset.plaudFlowJobId = renderId;
          renderSteps = matched.flow_steps;
          renderRunning = false;
        } else {
          renderSteps = getInlineActionFallbackSteps(kind, false);
          renderRunning = false;
        }
      }

      if (!renderSteps && isRowRunning) {
        renderSteps = getInlineActionFallbackSteps(kind, true);
        renderRunning = true;
      }

      if (!renderSteps || renderSteps.length === 0) return;

      const lastStep = renderSteps[renderSteps.length - 1];
      const renderSig = `${currentLang}|${renderId}|${renderRunning ? 1 : 0}|${renderSteps.length}|${lastStep?.key || ""}|${lastStep?.en || ""}`;
      if (host.dataset.plaudRenderSig === renderSig && host.childElementCount > 0) {
        return;
      }
      host.dataset.plaudRenderSig = renderSig;
      host.textContent = "";
      const drawer = createFlowDrawerEl(renderId, renderSteps, renderRunning, "plaud-flow-drawer-inline");
      if (drawer) host.appendChild(drawer);
    });
  }

  const INLINE_CHAT_EXCLUDE_SELECTOR = [
    "nav",
    "aside",
    "header",
    "form",
    "input",
    "textarea",
    "select",
    "script",
    "style",
    "code",
    "pre",
    "[role='dialog']",
    "[role='alertdialog']",
    "[role='menu']",
    "[role='menuitem']",
    "[role='listbox']",
    "[role='combobox']",
    "[data-radix-popper-content-wrapper]",
    "[data-testid*='nav']",
    "[data-testid*='sidebar']",
    "[data-testid*='agent-builder']",
    "#plaud-a2ui-panel",
    "#plaud-queue-panel",
    "#plaud-agent3-template-picker",
    "[data-plaud-inline-flow='true']",
    ".sr-only",
    "[data-testid='activity-phase-announcer']",
    "[aria-hidden='true']",
    "[data-testid='activity-phase-panel']",
    "[data-testid='tool-call-group-panel']",
    "[data-fold-panel]",
    ".plaud-doc-card",
    ".plaud-vtt-card",
    "[data-plaud-doc-card]",
    "[data-plaud-vtt-card]",
  ].join(", ");

  const CHAT_MESSAGE_SCOPE_SELECTOR =
    '.message-render, [data-message-id], [data-testid="message-item"], article, [data-testid="tool-call"], [data-testid="activity-phase-card"], [data-fold-root]';

  function isInsideChatMessageThread(el) {
    if (!el || typeof el.closest !== "function") return false;
    if (!el.closest("main")) return false;
    if (el.closest(INLINE_CHAT_EXCLUDE_SELECTOR)) return false;
    return Boolean(el.closest(CHAT_MESSAGE_SCOPE_SELECTOR));
  }

  function enhanceInlineToolCalls() {
    if (!document.body) return;
    deduplicateInlineFlowHosts();
    const chatRoot = document.querySelector("main");
    if (!chatRoot) {
      updateInlineChatFlows();
      return;
    }
    const walker = document.createTreeWalker(chatRoot, NodeFilter.SHOW_TEXT);
    const matches = [];
    let textNode = walker.nextNode();
    while (textNode) {
      const val = textNode.nodeValue || "";
      if (val.length > 0 && val.length < 240 && INLINE_ACTION_RE.test(val)) {
        const parentEl = textNode.parentElement;
        if (parentEl && isInsideChatMessageThread(parentEl)) {
          matches.push({ textNode, parentEl, rawVal: val });
        }
      }
      textNode = walker.nextNode();
    }

    if (!matches.length) {
      updateInlineChatFlows();
      return;
    }
    let foundNewRunning = false;
    let foundNewCompleted = false;
    const krisaTurnsWithPrimary = new Map();

    matches.forEach(({ textNode: tNode, parentEl, rawVal }) => {
      const kind = detectInlineActionKind(rawVal);
      if (!kind) return;
      const isRunning = INLINE_RUNNING_RE.test(rawVal) || (!INLINE_DONE_RE.test(rawVal) && /_action/i.test(rawVal));
      const msgTurn = getMessageTurnContainer(parentEl);
      if (kind === "krisa_doc" && msgTurn) {
        recordObservedKrisaTool(msgTurn, rawVal, isRunning);
      }
      const cleanLabel = getInlineActionLabel(kind, isRunning);
      const ownerBtn = parentEl.closest("button");
      const alreadyLabeledInBtn = ownerBtn
        ? Array.from(ownerBtn.querySelectorAll(`[data-plaud-action-kind="${kind}"]`)).find((el) => el !== parentEl)
        : null;
      if (alreadyLabeledInBtn) {
        tNode.nodeValue = "";
        parentEl.setAttribute("aria-hidden", "true");
      } else if (cleanLabel) {
        tNode.nodeValue = cleanLabel;
        if (kind === "krisa_doc" && msgTurn) {
          const kState = getOrCreateKrisaTurnState(msgTurn);
          if (kState && !kState.primaryTextNode) {
            kState.primaryTextNode = tNode;
            kState.primaryEl = parentEl;
          }
        }
      }
      parentEl.dataset.plaudActionKind = kind;
      parentEl.dataset.plaudActionRunning = isRunning ? "1" : "0";

      const anchorBlock = findOutermostToolCallBlock(parentEl, msgTurn);
      if (!anchorBlock || !anchorBlock.parentElement) return;
      if (anchorBlock.closest(".plaud-doc-card, .plaud-vtt-card, [data-plaud-doc-card], [data-plaud-vtt-card]")) return;

      // Collapse repeated krisa_mcp action blocks in the same turn into one clean header + Processing steps drawer
      if (kind === "krisa_doc" && msgTurn) {
        const primaryAnchor = krisaTurnsWithPrimary.get(msgTurn);
        if (primaryAnchor && primaryAnchor !== anchorBlock) {
          anchorBlock.style.display = "none";
          anchorBlock.dataset.plaudKrisaCollapsed = "1";
          const primaryHost = primaryAnchor.nextElementSibling;
          if (primaryHost && primaryHost.dataset && primaryHost.dataset.plaudInlineFlow === "true") {
            primaryHost.dataset.plaudActionRunning = isRunning ? "1" : "0";
          }
          return;
        }
        krisaTurnsWithPrimary.set(msgTurn, anchorBlock);
      }

      anchorBlock.dataset.plaudFlowAnchor = "1";

      let host = anchorBlock.nextElementSibling;
      const existingTurnHost = msgTurn ? msgTurn.querySelector('[data-plaud-inline-flow="true"]') : null;

      if (!host || host.dataset.plaudInlineFlow !== "true") {
        if (existingTurnHost && existingTurnHost.previousElementSibling === anchorBlock) {
          existingTurnHost.dataset.plaudActionKind = kind;
          existingTurnHost.dataset.plaudActionRunning = isRunning ? "1" : "0";
          return;
        }
        if (existingTurnHost) {
          // Move or replace any stale host in the same turn so strictly ONE host exists directly after anchorBlock
          existingTurnHost.remove();
        }
        host = document.createElement("div");
        host.className = "plaud-inline-flow-host";
        host.dataset.plaudInlineFlow = "true";
        host.dataset.plaudInlineId = `inline-${++inlineFlowCounter}`;
        host.dataset.plaudActionKind = kind;
        host.dataset.plaudActionRunning = isRunning ? "1" : "0";
        anchorBlock.insertAdjacentElement("afterend", host);
        if (isRunning) {
          foundNewRunning = true;
        } else {
          foundNewCompleted = true;
        }
      } else {
        host.dataset.plaudActionKind = kind;
        host.dataset.plaudActionRunning = isRunning ? "1" : "0";
      }
    });

    // Also hide raw "Conversation summarized" dividers inside KRISA turns that already have a Processing steps timeline
    chatRoot.querySelectorAll('[data-plaud-inline-flow="true"][data-plaud-action-kind="krisa_doc"]').forEach((krisaHost) => {
      const turn = getMessageTurnContainer(krisaHost);
      if (!turn) return;
      const turnWalker = document.createTreeWalker(turn, NodeFilter.SHOW_TEXT);
      let n = turnWalker.nextNode();
      while (n) {
        if (CONVO_SUMMARIZED_RE.test(n.nodeValue || "")) {
          const el = n.parentElement;
          if (el && !el.closest('[data-plaud-inline-flow="true"]')) {
            const sumBlock = findOutermostToolCallBlock(el, turn) || el.closest("div, button");
            if (sumBlock && sumBlock !== turn && !sumBlock.contains(krisaHost)) {
              sumBlock.style.display = "none";
              sumBlock.dataset.plaudKrisaCollapsed = "1";
            }
          }
        }
        n = turnWalker.nextNode();
      }
    });

    updateInlineChatFlows();
    if (foundNewRunning || foundNewCompleted) {
      fetchQueueStatus();
      scheduleQueuePoll();
    }
  }

  // ---------------------------------------------------------------------------
  // Live Async Job Poller & Chat Message Hydration (Agent 1 VTT & Agent 2 PDF)
  // ---------------------------------------------------------------------------
  const PENDING_JOB_ID_RE =
    /(?:Job\s*ID|ID\s*Tugasan)\s*[:：]\s*`?([a-f0-9]{10,36})(?=`|[\s'"\)\],.!?;:])|\/api\/v1\/jobs\/([a-f0-9]{10,36})(?=[\s`'"\)\],.!?;:]|$)/i;
  const pendingJobPollers = new Map(); // jobId -> { timerId, bindings: Map<HTMLElement, HTMLElement>, lastData, active }

  function renderJobHydrationCard(container, card, jobId, data) {
    const status = String((data && data.status) || "processing").toLowerCase();
    const progress = Number((data && data.progress) || 0);
    const qPos = Number((data && data.queue_position) || 1);
    const sig = `${status}|${progress}|${qPos}|${currentLang}|${(data && data.vtt_download_url) || ""}|${(data && data.pdf_download_url) || ""}|${(data && data.error) || ""}`;
    if (card.dataset.plaudRenderSig === sig) {
      return;
    }
    card.dataset.plaudRenderSig = sig;
    card.dataset.plaudJobStatus = status;
    container.dataset.plaudJobHydrated = status;

    // Keep React's original message container intact in the DOM, just hide it visually
    if (container.style.display !== "none") {
      container.style.display = "none";
    }

    card.textContent = "";

    if (status === "completed") {
      const hasVtt = Boolean(data.vtt_download_url);
      const hasMinutes = Boolean(data.pdf_download_url || data.markdown_minutes);

      if (hasVtt) {
        const fname = String(data.filename || data.source_filename || "transcript.vtt");
        const dur = Number(data.duration_seconds || 0).toFixed(2).replace(/\.00$/, "");
        const lang = String(data.language || "auto");
        const segs = Number(data.segment_count || 0);

        const headerRow = document.createElement("div");
        headerRow.style.cssText = "font-size:14px;line-height:1.5;";
        const lbl = document.createElement("strong");
        lbl.textContent = `${t("pendingJobFileLabel")} `;
        const codeEl = document.createElement("code");
        codeEl.textContent = fname;
        const metaSpan = document.createElement("span");
        metaSpan.style.opacity = "0.85";
        metaSpan.textContent = ` (${t("pendingJobDurationLangSeg", { duration: dur, lang, count: segs })})`;
        headerRow.append(lbl, codeEl, metaSpan);
        card.appendChild(headerRow);

        const actionsRow = document.createElement("div");
        actionsRow.style.cssText = "display:flex;flex-wrap:wrap;gap:8px;align-items:center;";

        const vttLink = document.createElement("a");
        vttLink.href = String(data.vtt_download_url);
        vttLink.target = "_blank";
        vttLink.rel = "noopener noreferrer";
        vttLink.textContent = t("downloadVtt");
        vttLink.style.cssText =
          "display:inline-flex;align-items:center;padding:6px 12px;border-radius:8px;background:#2563eb;color:#fff;text-decoration:none;font-size:13px;font-weight:500;";
        actionsRow.appendChild(vttLink);

        if (data.canvas_url) {
          const canvasMatch = String(data.canvas_url).match(CANVAS_URL_RE);
          const canvasJobId = data.canvas_job_id || (canvasMatch && canvasMatch[1]);
          const canvasLink = document.createElement("a");
          canvasLink.href = String(data.canvas_url);
          canvasLink.className = "a2ui-canvas-pill";
          canvasLink.dataset.plaudA2uiBound = "1";
          canvasLink.textContent = t("pendingJobOpenCanvas");
          canvasLink.style.cssText =
            "display:inline-flex;align-items:center;padding:6px 12px;border-radius:8px;border:1px solid rgba(148,163,184,0.35);color:inherit;text-decoration:none;font-size:13px;font-weight:500;";
          if (canvasJobId) {
            canvasLink.addEventListener("click", (e) => {
              e.preventDefault();
              openCanvas(canvasJobId);
            });
          }
          actionsRow.appendChild(canvasLink);
        }
        card.appendChild(actionsRow);

        if (data.preview) {
          const details = document.createElement("details");
          details.style.cssText =
            "border:1px solid rgba(148,163,184,0.22);border-radius:8px;padding:8px 10px;background:rgba(15,15,18,0.45);";
          const summary = document.createElement("summary");
          summary.textContent = t("transcriptPreview");
          summary.style.cssText = "cursor:pointer;font-size:13px;font-weight:500;user-select:none;";
          const pre = document.createElement("pre");
          pre.textContent = String(data.preview);
          pre.style.cssText =
            "margin:8px 0 0;white-space:pre-wrap;word-break:break-word;font-size:12px;line-height:1.45;max-height:260px;overflow:auto;";
          details.append(summary, pre);
          card.appendChild(details);
        }
      } else if (hasMinutes) {
        const titleEl = document.createElement("div");
        titleEl.style.cssText = "font-size:15px;font-weight:600;";
        titleEl.textContent = String(data.title || data.filename || t("meetingMinutesFallback"));
        card.appendChild(titleEl);

        if (data.executive_summary) {
          const summaryP = document.createElement("p");
          summaryP.style.cssText = "margin:0;font-size:13px;line-height:1.5;opacity:0.9;";
          summaryP.textContent = String(data.executive_summary);
          card.appendChild(summaryP);
        }

        const actionsRow = document.createElement("div");
        actionsRow.style.cssText = "display:flex;flex-wrap:wrap;gap:8px;align-items:center;";

        if (data.pdf_download_url) {
          const pdfLink = document.createElement("a");
          pdfLink.href = String(data.pdf_download_url);
          pdfLink.target = "_blank";
          pdfLink.rel = "noopener noreferrer";
          pdfLink.textContent = t("downloadPdf");
          pdfLink.style.cssText =
            "display:inline-flex;align-items:center;padding:6px 12px;border-radius:8px;background:#2563eb;color:#fff;text-decoration:none;font-size:13px;font-weight:500;";
          actionsRow.appendChild(pdfLink);
        }
        if (data.docx_download_url) {
          const docxLink = document.createElement("a");
          docxLink.href = String(data.docx_download_url);
          docxLink.target = "_blank";
          docxLink.rel = "noopener noreferrer";
          docxLink.textContent = t("downloadDocx");
          docxLink.style.cssText =
            "display:inline-flex;align-items:center;padding:6px 12px;border-radius:8px;border:1px solid rgba(148,163,184,0.35);color:inherit;text-decoration:none;font-size:13px;font-weight:500;";
          actionsRow.appendChild(docxLink);
        }
        card.appendChild(actionsRow);
      }
    } else if (status === "failed" || status === "cancelled") {
      const errDiv = document.createElement("div");
      errDiv.style.cssText = "color:#f87171;font-size:13px;line-height:1.5;";
      errDiv.textContent =
        status === "cancelled"
          ? t("pendingJobCancelled")
          : t("pendingJobFailed", { error: String((data && data.error) || "Unknown error") });
      card.appendChild(errDiv);
    } else {
      const fname = String((data && data.filename) || "");

      const statusRow = document.createElement("div");
      statusRow.style.cssText = "display:flex;align-items:center;gap:8px;font-size:14px;font-weight:500;";
      const dot = document.createElement("span");
      dot.style.cssText =
        "width:8px;height:8px;border-radius:50%;background:#3b82f6;display:inline-block;flex-shrink:0;";
      const statusText = document.createElement("span");
      statusText.textContent =
        status === "queued"
          ? t("pendingJobQueued", { pos: qPos })
          : t("pendingJobProcessing") + (progress > 0 ? ` (${progress}%)` : "");
      statusRow.append(dot, statusText);
      card.appendChild(statusRow);

      if (fname) {
        const fileLine = document.createElement("div");
        fileLine.style.cssText = "font-size:13px;opacity:0.85;";
        const lbl = document.createElement("strong");
        lbl.textContent = `${t("pendingJobFileLabel")} `;
        const codeEl = document.createElement("code");
        codeEl.textContent = fname;
        fileLine.append(lbl, codeEl);
        card.appendChild(fileLine);
      }

      const hintLine = document.createElement("div");
      hintLine.style.cssText = "font-size:12px;opacity:0.7;";
      hintLine.textContent = `${t("pendingJobAutoUpdateHint")} (${jobId})`;
      card.appendChild(hintLine);

      const controlsRow = document.createElement("div");
      controlsRow.style.cssText =
        "display:flex;flex-wrap:wrap;align-items:center;justify-content:space-between;gap:8px;padding-top:6px;border-top:1px solid rgba(148,163,184,0.16);";

      const cancelHint = document.createElement("div");
      cancelHint.style.cssText = "font-size:12px;opacity:0.8;line-height:1.4;";
      const beforeTxt = document.createTextNode(t("pendingJobCancelHintBefore"));
      const queueLinkBtn = document.createElement("button");
      queueLinkBtn.type = "button";
      queueLinkBtn.textContent = t("aiQueue");
      queueLinkBtn.style.cssText =
        "background:none;border:none;padding:0;margin:0;color:#60a5fa;text-decoration:underline;cursor:pointer;font:inherit;";
      queueLinkBtn.addEventListener("click", (e) => {
        e.preventDefault();
        e.stopPropagation();
        if (!isQueueOpen) {
          toggleQueuePanel();
        } else {
          fetchQueueStatus();
        }
      });
      const afterTxt = document.createTextNode(t("pendingJobCancelHintAfter"));
      cancelHint.append(beforeTxt, queueLinkBtn, afterTxt);

      const cancelBtn = document.createElement("button");
      cancelBtn.type = "button";
      cancelBtn.textContent = t("cancel");
      cancelBtn.style.cssText =
        "display:inline-flex;align-items:center;padding:4px 10px;border-radius:7px;border:1px solid rgba(248,113,113,0.45);background:rgba(239,68,68,0.12);color:#fca5a5;font-size:12px;font-weight:500;cursor:pointer;flex-shrink:0;";
      cancelBtn.addEventListener("click", async (e) => {
        e.preventDefault();
        e.stopPropagation();
        if (cancelBtn.disabled) return;
        cancelBtn.disabled = true;
        cancelBtn.style.opacity = "0.6";
        cancelBtn.style.cursor = "default";
        cancelBtn.textContent = t("pendingJobCancelling");

        await executeQueueControl(jobId, "/cancel", "POST", cancelBtn);

        const pollerEntry = pendingJobPollers.get(jobId);
        const cancelledData = {
          ...(pollerEntry && pollerEntry.lastData ? pollerEntry.lastData : (data || {})),
          status: "cancelled",
        };
        if (pollerEntry) {
          pollerEntry.active = false;
          if (pollerEntry.timerId) {
            clearTimeout(pollerEntry.timerId);
            pollerEntry.timerId = null;
          }
          pollerEntry.lastData = cancelledData;
          pollerEntry.bindings.forEach((boundCard, el) => {
            if (el.isConnected && boundCard.isConnected) {
              renderJobHydrationCard(el, boundCard, jobId, cancelledData);
            }
          });
        } else {
          renderJobHydrationCard(container, card, jobId, cancelledData);
        }
        syncChatComposerLock();
      });

      controlsRow.append(cancelHint, cancelBtn);
      card.appendChild(controlsRow);
    }
  }

  function startPendingJobPoller(jobId, containerEl) {
    let entry = pendingJobPollers.get(jobId);
    if (!entry) {
      entry = { timerId: null, bindings: new Map(), lastData: null, active: false };
      pendingJobPollers.set(jobId, entry);
    }

    let card = entry.bindings.get(containerEl);
    if (!card || !card.isConnected) {
      card = document.createElement("div");
      card.className = "plaud-live-job-card";
      card.dataset.a2uiPendingJob = jobId;
      card.dataset.plaudLiveJobId = jobId;
      card.dataset.plaudJobStatus = "pending";
      card.style.cssText =
        "border:1px solid rgba(148,163,184,0.28);border-radius:12px;padding:14px 16px;background:rgba(30,30,34,0.72);color:inherit;display:flex;flex-direction:column;gap:10px;max-width:680px;";
      containerEl.insertAdjacentElement("afterend", card);
      entry.bindings.set(containerEl, card);
      syncChatComposerLock();
    }

    if (entry.lastData) {
      renderJobHydrationCard(containerEl, card, jobId, entry.lastData);
      syncChatComposerLock();
      const st = String(entry.lastData.status || "").toLowerCase();
      if (st === "completed" || st === "failed" || st === "cancelled") {
        return;
      }
    }

    if (entry.active) return;
    entry.active = true;

    const pollOnce = async () => {
      entry.bindings.forEach((boundCard, el) => {
        if (!el.isConnected) {
          if (boundCard && boundCard.isConnected) boundCard.remove();
          entry.bindings.delete(el);
        }
      });
      if (entry.bindings.size === 0) {
        entry.active = false;
        if (entry.timerId) clearTimeout(entry.timerId);
        entry.timerId = null;
        return;
      }

      try {
        const res = await fetch(`${API_BASE}/api/v1/jobs/${encodeURIComponent(jobId)}`, {
          cache: "no-store",
        });
        if (res.ok) {
          const data = await res.json();
          entry.lastData = data;
          entry.bindings.forEach((boundCard, el) => {
            if (el.isConnected && boundCard.isConnected) {
              renderJobHydrationCard(el, boundCard, jobId, data);
            }
          });
          syncChatComposerLock();
          const st = String(data.status || "").toLowerCase();
          if (st === "completed" || st === "failed" || st === "cancelled") {
            entry.active = false;
            entry.timerId = null;
            return;
          }
        } else if (res.status === 404) {
          entry.bindings.forEach((boundCard) => {
            if (boundCard && boundCard.isConnected) {
              boundCard.dataset.plaudJobStatus = "not_found";
            }
          });
          entry.active = false;
          entry.timerId = null;
          syncChatComposerLock();
          return;
        }
      } catch {
        // Transient network error — retry on next interval
      }
      entry.timerId = setTimeout(pollOnce, 4000);
    };

    pollOnce();
  }

  function enhancePendingJobMessages() {
    const candidates = document.querySelectorAll(
      ".markdown:not([data-a2ui-pending-job]), .prose:not([data-a2ui-pending-job]), [data-testid='message-content']:not([data-a2ui-pending-job]), .message-render:not([data-a2ui-pending-job])",
    );
    candidates.forEach((el) => {
      if (el.closest("#plaud-a2ui-panel, #plaud-queue-panel, .plaud-live-job-card, [data-a2ui-pending-job], [data-plaud-composer-lock-banner]")) return;
      // Skip if this message already contains completed download links
      if (el.querySelector('a[href*="/api/v1/vtt/"], a[href*="/api/v1/pdf/"]')) return;
      // Avoid matching outer wrapper if an inner .markdown/.prose child exists
      if (el.querySelector(".markdown, .prose")) return;

      const text = (el.textContent || "").trim();
      if (!text || text.length > 2000) return;
      const m = text.match(PENDING_JOB_ID_RE);
      if (!m) return;
      const jobId = m[1] || m[2];
      if (!jobId) return;

      // Strict idempotency guard BEFORE any DOM mutation
      el.dataset.a2uiPendingJob = jobId;
      startPendingJobPoller(jobId, el);
    });
  }

  // ---------------------------------------------------------------------------
  // Per-Chat Composer Lock (1 active task per chat) + Capture-Phase Blockers
  // ---------------------------------------------------------------------------
  let isChatComposerLocked = false;
  let lastLockStateKey = "";

  function getActiveChatPendingJobId() {
    const cards = document.querySelectorAll(".plaud-live-job-card[data-plaud-live-job-id]");
    for (const card of cards) {
      if (!card.isConnected) continue;
      const st = String(card.dataset.plaudJobStatus || "").toLowerCase();
      if (st === "pending" || st === "queued" || st === "processing") {
        return card.dataset.plaudLiveJobId || null;
      }
    }
    return null;
  }

  function findLibreChatComposerForm() {
    const forms = document.querySelectorAll("main form, form");
    for (const form of forms) {
      if (form.closest("#plaud-a2ui-panel, #plaud-queue-panel, [data-plaud-composer-lock-banner]")) continue;
      if (form.querySelector("textarea, [contenteditable='true'], input[type='file']")) {
        return form;
      }
    }
    return null;
  }

  function triggerLibreChatNewChat() {
    const selectors = [
      'a[href="/c/new"]',
      'button[data-testid="new-chat-button"]',
      'a[data-testid="new-chat-button"]',
      'button[aria-label*="New chat" i]',
      'button[aria-label*="Chat baharu" i]',
    ];
    for (const sel of selectors) {
      const btn = document.querySelector(sel);
      if (btn && !btn.closest("#plaud-a2ui-panel, #plaud-queue-panel, [data-plaud-composer-lock-banner]")) {
        btn.click();
        return;
      }
    }
    window.location.href = "/c/new";
  }

  function buildComposerLockBanner(jobId) {
    const banner = document.createElement("div");
    banner.className = "plaud-composer-lock-banner";
    banner.setAttribute("data-plaud-composer-lock-banner", "true");
    banner.setAttribute("role", "status");
    banner.dataset.plaudLockJobId = jobId || "";

    const msgSpan = document.createElement("span");
    msgSpan.textContent = t("composerLockMessage");

    const actions = document.createElement("div");
    actions.className = "plaud-composer-lock-actions";

    const newChatBtn = document.createElement("button");
    newChatBtn.type = "button";
    newChatBtn.className = "plaud-composer-lock-btn";
    newChatBtn.textContent = t("composerLockNewChat");
    newChatBtn.addEventListener("click", (e) => {
      e.preventDefault();
      e.stopPropagation();
      triggerLibreChatNewChat();
    });

    const queueLink = document.createElement("button");
    queueLink.type = "button";
    queueLink.className = "plaud-composer-lock-link";
    queueLink.textContent = t("composerLockViewQueue");
    queueLink.addEventListener("click", (e) => {
      e.preventDefault();
      e.stopPropagation();
      if (!isQueueOpen) {
        toggleQueuePanel();
      } else {
        fetchQueueStatus();
      }
    });

    actions.append(newChatBtn, queueLink);
    banner.append(msgSpan, actions);
    return banner;
  }

  function syncChatComposerLock() {
    const activeJobId = getActiveChatPendingJobId();
    const shouldLock = Boolean(activeJobId);
    const convPath = `${window.location.pathname}${window.location.search}`;
    const stateKey = `${shouldLock}|${convPath}|${currentLang}|${activeJobId || ""}`;

    const form = findLibreChatComposerForm();
    const existingBanner = document.querySelector('[data-plaud-composer-lock-banner="true"]');

    // Skip DOM mutations if state signature is unchanged and DOM matches expected lock state
    if (
      stateKey === lastLockStateKey &&
      (!shouldLock || (form && form.classList.contains("plaud-composer-locked") && existingBanner && existingBanner.isConnected))
    ) {
      isChatComposerLocked = shouldLock;
      return;
    }

    lastLockStateKey = stateKey;
    isChatComposerLocked = shouldLock;

    if (!shouldLock) {
      document.querySelectorAll("form.plaud-composer-locked").forEach((f) => {
        f.classList.remove("plaud-composer-locked");
      });
      document.querySelectorAll('[data-plaud-composer-lock-banner="true"]').forEach((b) => {
        b.remove();
      });
      return;
    }

    if (!form) return;

    document.querySelectorAll("form.plaud-composer-locked").forEach((f) => {
      if (f !== form) f.classList.remove("plaud-composer-locked");
    });
    if (!form.classList.contains("plaud-composer-locked")) {
      form.classList.add("plaud-composer-locked");
    }

    // Blur composer textarea if currently focused
    if (document.activeElement && form.contains(document.activeElement) && typeof document.activeElement.blur === "function") {
      try { document.activeElement.blur(); } catch {}
    }

    const newBanner = buildComposerLockBanner(activeJobId);
    if (existingBanner && existingBanner.isConnected) {
      existingBanner.replaceWith(newBanner);
    } else {
      form.insertAdjacentElement("beforebegin", newBanner);
    }
  }

  function isTargetInsideLockedComposer(target) {
    if (!isChatComposerLocked || !target || typeof target.closest !== "function") return false;
    if (target.closest("#plaud-a2ui-panel, #plaud-queue-panel, [data-plaud-composer-lock-banner]")) return false;
    return Boolean(target.closest("form.plaud-composer-locked"));
  }

  // Capture-phase blockers: 100% immune to React re-renders
  document.addEventListener(
    "keydown",
    (e) => {
      if (!isChatComposerLocked) return;
      if (isTargetInsideLockedComposer(e.target)) {
        if (e.key === "Enter" || !e.ctrlKey && !e.metaKey && !e.altKey) {
          e.preventDefault();
          e.stopImmediatePropagation();
        }
      }
    },
    true,
  );

  document.addEventListener(
    "submit",
    (e) => {
      if (!isChatComposerLocked) return;
      if (isTargetInsideLockedComposer(e.target)) {
        e.preventDefault();
        e.stopImmediatePropagation();
      }
    },
    true,
  );

  ["paste", "drop", "dragover"].forEach((evtName) => {
    document.addEventListener(
      evtName,
      (e) => {
        if (!isChatComposerLocked) return;
        const target = e.target;
        if (target && typeof target.closest === "function") {
          if (target.closest("#plaud-a2ui-panel, #plaud-queue-panel, [data-plaud-composer-lock-banner]")) return;
          if (target.closest("form.plaud-composer-locked") || (evtName !== "paste" && target.closest("main"))) {
            e.preventDefault();
            e.stopImmediatePropagation();
          }
        }
      },
      true,
    );
  });

  function scanForCanvasLinks() {
    if (isScanningCanvasDom) return;
    isScanningCanvasDom = true;
    try {
      ensureQueueSidebarButton();
      if (isQueueOpen) {
        updateQueuePanelOffset();
      }
      enhanceInlineToolCalls();
      enhancePendingJobMessages();
      syncChatComposerLock();
      enhanceVttPreviews();
      enhanceVttDownloadCards();
      enhanceDocDownloadCards();
      enhanceLibreChatToasts();

      const anchors = document.querySelectorAll('a[href*="/api/v1/canvas/"]');
      anchors.forEach((a) => {
        if (a.closest("#plaud-a2ui-panel, #plaud-queue-panel, [data-plaud-doc-hidden='true']")) return;
        const m = (a.getAttribute("href") || "").match(CANVAS_URL_RE);
        if (!m) return;
        const msgScope = a.closest(".markdown, .prose, [data-testid='message-content'], .message-render, article");
        if (
          msgScope &&
          msgScope.querySelector(
            'a[href*="/api/v1/pdf/"], a[href*="/api/v1/docx/"], a[href*="/api/v1/krisa/files/"]'
          ) &&
          !msgScope.querySelector('a[href*="/api/v1/vtt/"]')
        ) {
          const li = a.closest("li");
          if (li && li.querySelectorAll("a").length === 1) {
            li.style.display = "none";
          } else {
            a.style.display = "none";
          }
          return;
        }
        const jobId = m[1];
        if (!a.dataset.plaudA2uiBound) {
          a.dataset.plaudA2uiBound = "1";
          a.classList.add("a2ui-canvas-pill");
          a.addEventListener("click", (e) => {
            e.preventDefault();
            openCanvas(jobId);
          });
        }
        const parentLi = a.closest("li");
        if (parentLi) {
          parentLi.style.listStyle = "none";
          parentLi.style.marginLeft = "0";
          const parentList = parentLi.parentElement;
          if (parentList && (parentList.tagName === "UL" || parentList.tagName === "OL")) {
            parentList.style.listStyle = "none";
            parentList.style.paddingLeft = "0";
          }
        }
        if (!seenJobIds.has(jobId)) {
          seenJobIds.add(jobId);
          openCanvas(jobId, { auto: true });
        }
      });
    } finally {
      isScanningCanvasDom = false;
    }
  }

  const AUDIO_EXT_RE = /\.(wav|mp3|m4a|ogg|flac|webm|aac|mp4|opus)$/i;

  function isVttAgentActive() {
    if (window.location.search.includes("agent_xFdsIgcS_-FP_q5HS2SFI")) return true;
    const headerButtons = document.querySelectorAll("header button, [data-testid='model-selector'] button, button[aria-haspopup='menu']");
    for (const btn of headerButtons) {
      const txt = (btn.textContent || "").trim();
      if (txt === "VTT") return true;
    }
    const headings = document.querySelectorAll("main h1, main h2, main div");
    for (const h of headings) {
      if (h.children.length === 0 && (h.textContent || "").trim() === "VTT") return true;
    }
    return false;
  }

  function showCustomErrorToast(message) {
    const existing = document.getElementById("plaud-custom-error-toast");
    if (existing) existing.remove();
    const toast = document.createElement("div");
    toast.id = "plaud-custom-error-toast";
    toast.setAttribute("role", "alert");
    toast.style.cssText =
      "position:fixed;top:64px;left:50%;transform:translateX(-50%);z-index:10060;background:#dc2626;color:#fff;padding:10px 14px;border-radius:10px;box-shadow:0 8px 24px rgba(0,0,0,0.32);display:flex;align-items:center;gap:10px;font-size:13px;font-weight:500;max-width:min(92vw,520px);";
    const span = document.createElement("span");
    span.textContent = message;
    const closeBtn = document.createElement("button");
    closeBtn.type = "button";
    closeBtn.className = "plaud-toast-close-btn";
    closeBtn.setAttribute("aria-label", currentLang === "bm" ? "Tutup notifikasi" : "Close notification");
    closeBtn.textContent = "×";
    closeBtn.onclick = () => toast.remove();
    toast.append(span, closeBtn);
    document.body.appendChild(toast);
    setTimeout(() => {
      if (toast.isConnected) {
        toast.style.transition = "opacity 180ms ease";
        toast.style.opacity = "0";
        setTimeout(() => toast.remove(), 200);
      }
    }, 4500);
  }

  // Track last valid file selection, block spurious empty-file change events, and validate audio for VTT agent
  let lastValidFileSelectAt = 0;
  document.addEventListener(
    "change",
    (e) => {
      const target = e.target;
      if (target && target.tagName === "INPUT" && target.type === "file") {
        const files = target.files;
        if (!files || files.length === 0) {
          e.stopImmediatePropagation();
          return;
        }
        if (isVttAgentActive()) {
          for (let i = 0; i < files.length; i++) {
            const fname = String(files[i]?.name || "");
            if (fname && !AUDIO_EXT_RE.test(fname)) {
              e.stopImmediatePropagation();
              e.preventDefault();
              try { target.value = ""; } catch {}
              const msg =
                currentLang === "bm"
                  ? "Format fail tidak disokong. Sila muat naik fail audio (.wav, .mp3, .m4a, .ogg)."
                  : "Unsupported file format. Please upload an audio file (.wav, .mp3, .m4a, .ogg).";
              showCustomErrorToast(msg);
              return;
            }
          }
        }
        let totalSize = 0;
        for (let i = 0; i < files.length; i++) {
          totalSize += Number(files[i]?.size || 0);
        }
        if (totalSize > 0) {
          lastValidFileSelectAt = Date.now();
        }
      }
    },
    true,
  );

  // Close & unmount PDF preview panel cleanly and re-sync composer lock on SPA route changes
  let lastObservedPath = window.location.pathname;
  function checkRouteChangeForPanel() {
    if (window.location.pathname !== lastObservedPath) {
      lastObservedPath = window.location.pathname;
      if (isOpen) {
        closePanel();
      }
      syncChatComposerLock();
      scheduleCanvasScan();
    }
  }
  window.addEventListener("popstate", checkRouteChangeForPanel);
  try {
    const _origPushState = history.pushState;
    history.pushState = function () {
      const ret = _origPushState.apply(this, arguments);
      setTimeout(checkRouteChangeForPanel, 0);
      return ret;
    };
    const _origReplaceState = history.replaceState;
    history.replaceState = function () {
      const ret = _origReplaceState.apply(this, arguments);
      setTimeout(checkRouteChangeForPanel, 0);
      return ret;
    };
  } catch {}

  function dismissToastEl(toastEl) {
    if (!toastEl || !toastEl.isConnected) return;
    const nativeClose = toastEl.querySelector('button[aria-label*="close" i], button[toast-close], [data-radix-toast-close]');
    if (nativeClose && !nativeClose.classList.contains("plaud-toast-close-btn")) {
      try { nativeClose.click(); } catch {}
    }
    toastEl.style.transition = "opacity 180ms ease";
    toastEl.style.opacity = "0";
    setTimeout(() => {
      try { toastEl.style.display = "none"; } catch {}
    }, 190);
  }

  function enhanceVttStatusAndErrors() {
    if (!document.body) return;
    const vttLabel = currentLang === "bm" ? "Mentranskripsi audio ke VTT" : "Transcribing audio to VTT";
    const minutesLabel = currentLang === "bm" ? "Menyediakan minit mesyuarat" : "Preparing meeting minutes";

    // Sync CSS shimmer overlay data-text and tooltip title so raw tool names never paint over localized labels
    document.querySelectorAll('.shimmer-copy[data-text], .tool-status-text[title]').forEach((el) => {
      if (el.closest("#plaud-a2ui-panel, #plaud-queue-panel")) return;
      const dt = el.getAttribute("data-text") || "";
      if (/Running\s+transcribe_aud/i.test(dt)) {
        el.setAttribute("data-text", vttLabel);
      } else if (/Running\s+process_meeting/i.test(dt)) {
        el.setAttribute("data-text", minutesLabel);
      }
      const tt = el.getAttribute("title") || "";
      if (/Running\s+transcribe_aud/i.test(tt)) {
        el.setAttribute("title", vttLabel);
      } else if (/Running\s+process_meeting/i.test(tt)) {
        el.setAttribute("title", minutesLabel);
      }
    });

    const walker = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
    let node;
    while ((node = walker.nextNode())) {
      const val = node.nodeValue || "";
      if (!val || val.length > 300) continue;
      const parent = node.parentElement;
      if (!parent || parent.closest("#plaud-a2ui-panel, #plaud-queue-panel, script, style, textarea, input")) continue;

      // 1. Hide or replace raw "Running transcribe_aud..." / "Running process_meeting..." so they never overlap EN/BM status headers
      if (/Running\s+transcribe_aud/i.test(val)) {
        const headerContainer = parent.closest("button, [role='button'], [data-testid*='tool'], div");
        const containerText = (headerContainer && headerContainer.textContent) || "";
        if (/Mentranskripsi audio ke VTT|Transcribing audio to VTT/i.test(containerText)) {
          node.nodeValue = "";
          if (parent.childNodes.length === 1 && !(parent.textContent || "").trim()) {
            parent.style.display = "none";
          }
        } else {
          node.nodeValue = currentLang === "bm" ? "Mentranskripsi audio ke VTT" : "Transcribing audio to VTT";
        }
      } else if (/Running\s+process_meeting/i.test(val)) {
        const headerContainer = parent.closest("button, [role='button'], [data-testid*='tool'], div");
        const containerText = (headerContainer && headerContainer.textContent) || "";
        if (/Menyediakan minit mesyuarat|Preparing meeting minutes|Generating meeting minutes/i.test(containerText)) {
          node.nodeValue = "";
          if (parent.childNodes.length === 1 && !(parent.textContent || "").trim()) {
            parent.style.display = "none";
          }
        } else {
          node.nodeValue = currentLang === "bm" ? "Menyediakan minit mesyuarat" : "Preparing meeting minutes";
        }
      }

      // 2. Replace raw 400 transcribe error & fix false "Transcribed audio to VTT" header in the same turn
      if (/Failed to transcribe:\s*Request failed with status code 400/i.test(val)) {
        const friendly =
          currentLang === "bm"
            ? "Format fail tidak disokong. Sila muat naik fail audio (.wav, .mp3, .m4a, .ogg)."
            : "Unsupported file format. Please upload an audio file (.wav, .mp3, .m4a, .ogg).";
        node.nodeValue = friendly;
        const turn = parent.closest("article, [data-testid*='message'], .message-render") || parent.parentElement;
        if (turn) {
          const w2 = document.createTreeWalker(turn, NodeFilter.SHOW_TEXT);
          let n2;
          while ((n2 = w2.nextNode())) {
            const t2 = (n2.nodeValue || "").trim();
            if (t2 === "Transcribed audio to VTT" || t2 === "Audio telah ditranskripsi ke VTT") {
              n2.nodeValue = currentLang === "bm" ? "Transkripsi gagal" : "Transcription failed";
            }
          }
        }
      }
    }
  }

  function enhanceLibreChatToasts() {
    checkRouteChangeForPanel();
    enhanceVttStatusAndErrors();
    const candidates = document.querySelectorAll(
      '[role="status"], [role="alert"], [data-radix-toast-viewport] > li, .toast-root > div, div.pointer-events-auto',
    );
    const now = Date.now();
    candidates.forEach((el) => {
      if (el.closest("#plaud-a2ui-panel, #plaud-queue-panel")) return;
      const text = (el.textContent || "").trim();
      if (!text) return;

      const isEmptyErr = text.includes("Empty files are not allowed");
      const isTypeErr = text.includes("Unable to determine file type for");
      if (!isEmptyErr && !isTypeErr) return;

      // Find the outermost visible toast box (usually has red bg or role="status"/"alert")
      const toastBox =
        el.closest('[role="alert"], [role="status"], [data-state="open"], .bg-red-500, .bg-destructive') || el;

      if (isEmptyErr) {
        const hasAttachedFile = Boolean(document.querySelector('form [data-testid="file-preview"], form [class*="file"], form button[aria-label*="Remove"]'));
        if (now - lastValidFileSelectAt < 5000 || hasAttachedFile) {
          toastBox.style.display = "none";
          return;
        }
      }

      if (isTypeErr) {
        const bmMsg = "Format fail tidak disokong. Sila muat naik fail transkrip berformat .vtt atau .json sahaja.";
        // Replace text node(s) cleanly without wiping icons/buttons
        const walker = document.createTreeWalker(toastBox, NodeFilter.SHOW_TEXT);
        let replaced = false;
        let node;
        while ((node = walker.nextNode())) {
          if ((node.nodeValue || "").includes("Unable to determine file type for")) {
            node.nodeValue = bmMsg;
            replaced = true;
          }
        }
        if (!replaced) {
          el.textContent = bmMsg;
        }
      }

      if (toastBox.dataset.plaudToastBound === "1") return;
      toastBox.dataset.plaudToastBound = "1";

      // Ensure toast is positioned below header bar (never overlapping Presets / New chat buttons)
      let fixedAncestor = toastBox;
      while (fixedAncestor && fixedAncestor !== document.body) {
        if (window.getComputedStyle(fixedAncestor).position === "fixed") {
          fixedAncestor.style.top = "64px";
          fixedAncestor.style.zIndex = "10050";
          break;
        }
        fixedAncestor = fixedAncestor.parentElement;
      }

      // Add a close button if none exists
      if (!toastBox.querySelector(".plaud-toast-close-btn")) {
        const closeBtn = document.createElement("button");
        closeBtn.type = "button";
        closeBtn.className = "plaud-toast-close-btn";
        closeBtn.setAttribute("aria-label", "Tutup notifikasi");
        closeBtn.textContent = "×";
        closeBtn.onclick = (ev) => {
          ev.stopPropagation();
          dismissToastEl(toastBox);
        };
        toastBox.appendChild(closeBtn);
      }

      // Auto-dismiss after 4.5 seconds
      setTimeout(() => dismissToastEl(toastBox), 4500);
    });
  }

  let scanDebounceTimer = null;
  function scheduleCanvasScan() {
    if (scanDebounceTimer !== null) return;
    scanDebounceTimer = setTimeout(() => {
      scanDebounceTimer = null;
      scanForCanvasLinks();
    }, 180);
  }

  const observer = new MutationObserver(() => scheduleCanvasScan());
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
  // ---------------------------------------------------------------------------
  // Phase 2: Loose RSI Integration (Normalize, Auto-Learn, RSI Kamus Drawer)
  // ---------------------------------------------------------------------------

  function ensureRsiStyles() {
    if (document.getElementById("plaud-rsi-styles")) return;
    const style = document.createElement("style");
    style.id = "plaud-rsi-styles";
    style.textContent = `
      .rsi-inline-strip {
        margin: 8px 0 10px 0;
        padding: 8px 10px;
        border-radius: 8px;
        background: rgba(255, 255, 255, 0.04);
        border: 1px solid rgba(255, 255, 255, 0.1);
        display: flex;
        flex-direction: column;
        gap: 6px;
        font-size: 12px;
        color: #e5e5e5;
      }
      .rsi-offline-notice { color: #fbbf24; }
      .rsi-summary-text { color: #86efac; }
      .rsi-chips-wrap { display: flex; flex-wrap: wrap; gap: 6px; }
      .rsi-suggestion-chip {
        display: inline-flex;
        align-items: center;
        gap: 6px;
        padding: 3px 8px;
        border-radius: 999px;
        background: #262626;
        border: 1px solid #404040;
        font-size: 12px;
        color: #f5f5f5;
      }
      .rsi-chip-btn {
        border: none;
        border-radius: 4px;
        padding: 2px 6px;
        font-size: 11px;
        cursor: pointer;
        font-weight: 500;
      }
      .rsi-chip-accept { background: #166534; color: #dcfce7; }
      .rsi-chip-accept:hover { background: #15803d; }
      .rsi-chip-reject { background: #7f1d1d; color: #fee2e2; }
      .rsi-chip-reject:hover { background: #991b1b; }
      #plaud-rsi-kamus-backdrop {
        position: fixed;
        inset: 0;
        background: rgba(0, 0, 0, 0.55);
        z-index: 100050;
        display: flex;
        justify-content: flex-end;
      }
      #plaud-rsi-kamus-drawer {
        width: min(560px, 96vw);
        height: 100vh;
        background: #171717;
        color: #e5e5e5;
        border-left: 1px solid #2f2f2f;
        display: flex;
        flex-direction: column;
        box-shadow: -8px 0 24px rgba(0, 0, 0, 0.45);
        font-family: inherit;
      }
      .rsi-kamus-head {
        display: flex;
        align-items: center;
        justify-content: space-between;
        padding: 14px 16px;
        border-bottom: 1px solid #2f2f2f;
      }
      .rsi-kamus-head h3 { margin: 0; font-size: 15px; font-weight: 600; color: #f5f5f5; }
      .rsi-kamus-body {
        flex: 1;
        overflow-y: auto;
        padding: 14px 16px;
        display: flex;
        flex-direction: column;
        gap: 12px;
      }
      .rsi-kpi-grid {
        display: grid;
        grid-template-columns: repeat(4, 1fr);
        gap: 8px;
      }
      .rsi-kpi-card {
        background: #212121;
        border: 1px solid #2f2f2f;
        border-radius: 8px;
        padding: 8px 10px;
        text-align: center;
      }
      .rsi-kpi-val { font-size: 17px; font-weight: 700; color: #f5f5f5; }
      .rsi-kpi-lbl { font-size: 11px; color: #a3a3a3; margin-top: 2px; }
      .rsi-filter-bar {
        display: flex;
        flex-wrap: wrap;
        gap: 6px;
        align-items: center;
      }
      .rsi-pill {
        background: #212121;
        color: #d4d4d4;
        border: 1px solid #3a3a3a;
        border-radius: 999px;
        padding: 4px 10px;
        font-size: 12px;
        cursor: pointer;
      }
      .rsi-pill.active { background: #e5e5e5; color: #171717; border-color: #e5e5e5; font-weight: 600; }
      .rsi-select, .rsi-input {
        background: #212121;
        color: #f5f5f5;
        border: 1px solid #3a3a3a;
        border-radius: 6px;
        padding: 5px 8px;
        font-size: 12px;
      }
      .rsi-rules-list { display: flex; flex-direction: column; gap: 6px; }
      .rsi-rule-row {
        display: flex;
        align-items: center;
        justify-content: space-between;
        gap: 8px;
        padding: 8px 10px;
        background: #212121;
        border: 1px solid #2f2f2f;
        border-radius: 8px;
        font-size: 12px;
      }
      .rsi-rule-main { display: flex; flex-direction: column; gap: 2px; min-width: 0; }
      .rsi-rule-pair { font-weight: 600; color: #f5f5f5; word-break: break-word; }
      .rsi-rule-meta { font-size: 11px; color: #a3a3a3; }
      .rsi-rule-actions { display: flex; gap: 4px; flex-shrink: 0; align-items: center; }
      .rsi-chip-btn:disabled { opacity: 0.55; cursor: not-allowed; }
      .rsi-chip-confirm { background: #dc2626; color: #ffffff; border: 1px solid #ef4444; font-weight: 600; }
      .rsi-chip-cancel { background: #333333; color: #e5e5e5; border: 1px solid #4b5563; }
      .rsi-undo-bar {
        display: flex;
        align-items: center;
        justify-content: space-between;
        gap: 10px;
        padding: 8px 12px;
        background: #1f2937;
        border: 1px solid #3b82f6;
        border-radius: 8px;
        color: #f3f4f6;
        font-size: 12px;
      }
      .rsi-undo-bar.rsi-undo-error { border-color: #ef4444; background: #2c1618; }
      .rsi-undo-text { flex: 1; min-width: 0; word-break: break-word; }
      .rsi-undo-err-msg { color: #fca5a5; font-size: 11px; margin-top: 3px; }
      .rsi-undo-btn {
        background: #2563eb;
        color: #ffffff;
        border: none;
        border-radius: 6px;
        padding: 4px 10px;
        font-size: 12px;
        font-weight: 600;
        cursor: pointer;
        flex-shrink: 0;
      }
      .rsi-undo-btn:disabled { opacity: 0.6; cursor: not-allowed; }
      .rsi-status-badge {
        display: inline-block;
        padding: 1px 6px;
        border-radius: 4px;
        font-size: 10px;
        font-weight: 600;
        text-transform: uppercase;
        margin-right: 6px;
      }
      .rsi-badge-verified { background: #14532d; color: #86efac; }
      .rsi-badge-candidate { background: #713f12; color: #fde047; }
      .rsi-badge-blocked { background: #7f1d1d; color: #fca5a5; }
      .rsi-add-form {
        background: #212121;
        border: 1px solid #2f2f2f;
        border-radius: 8px;
        padding: 10px;
        display: flex;
        flex-direction: column;
        gap: 8px;
      }
      .rsi-add-row { display: grid; grid-template-columns: 1fr 1fr; gap: 6px; }
    `;
    document.head.appendChild(style);
  }

  function applyNormalizedVttToCues(normalizedVtt) {
    const lines = String(normalizedVtt || "").split(/\r?\n/);
    const cueLines = [];
    let inCue = false;
    for (const line of lines) {
      const s = line.trim();
      if (!s) {
        inCue = false;
        continue;
      }
      if (/^\d{2}:\d{2}:\d{2}\.\d{3}\s*-->\s*\d{2}:\d{2}:\d{2}\.\d{3}/.test(s)) {
        inCue = true;
        continue;
      }
      if (inCue) {
        cueLines.push(s);
        inCue = false;
      }
    }
    const sortedIndices = cuesState
      .map((c, idx) => ({ c, idx }))
      .filter(({ c }) => String(c?.text || "").trim().length > 0)
      .sort((a, b) => (Number(a.c?.start) || 0) - (Number(b.c?.start) || 0));

    if (cueLines.length !== sortedIndices.length) return false;

    for (let i = 0; i < sortedIndices.length; i++) {
      const targetCue = cuesState[sortedIndices[i].idx];
      const speaker = String(targetCue.speaker || "").trim();
      let nextText = cueLines[i];
      if (speaker && nextText.startsWith(`${speaker}:`)) {
        nextText = nextText.slice(speaker.length + 1).trim();
      }
      targetCue.text = nextText;
    }
    return true;
  }

  async function runRsiNormalizeOnVtt() {
    if (isRsiNormalizing) return;
    ensureRsiStyles();
    isRsiNormalizing = true;
    rsiOfflineNotice = "";
    renderPanel();

    try {
      const currentVtt = cuesToVttTextOnly(cuesState);
      const resp = await fetch(`${RSI_API_BASE}/api/v1/rsi/normalize`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          format: "vtt",
          profiles: ["global_malay_dialects"],
          text: currentVtt,
        }),
      });
      if (!resp.ok) throw new Error(`HTTP ${resp.status}`);
      const data = await resp.json();

      const applied = Array.isArray(data.applied_rules) ? data.applied_rules : [];
      rsiSuggestions = Array.isArray(data.suggestions) ? data.suggestions : [];

      if (applied.length > 0 && typeof data.normalized === "string") {
        preRsiCuesSnapshot = JSON.parse(JSON.stringify(cuesState));
        applyNormalizedVttToCues(data.normalized);
        setUnsavedChanges(true);
        const totalFixes = applied.reduce((acc, r) => acc + (Number(r.count) || 1), 0);
        const examples = applied
          .slice(0, 4)
          .map((r) => `${r.source_text} → ${r.target_text}`)
          .join(", ");
        rsiSummaryText = t("rsiAutoFixedSummary", { count: totalFixes, examples });
      } else {
        rsiSummaryText = t("rsiNoChanges");
      }
    } catch (_err) {
      rsiOfflineNotice = t("rsiOfflineNotice");
    } finally {
      isRsiNormalizing = false;
      renderPanel();
    }
  }

  function undoRsiNormalizeOnVtt() {
    if (!preRsiCuesSnapshot) return;
    cuesState = JSON.parse(JSON.stringify(preRsiCuesSnapshot));
    preRsiCuesSnapshot = null;
    rsiSummaryText = "";
    setUnsavedChanges(true);
    renderPanel();
  }

  async function handleRsiSuggestionDecision(sug, decision) {
    if (decision === "accept") {
      if (!preRsiCuesSnapshot) {
        preRsiCuesSnapshot = JSON.parse(JSON.stringify(cuesState));
      }
      const escaped = String(sug.source_text || "").replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
      const re = new RegExp(`(?<!\\w)${escaped}(?!\\w)`, "gi");
      cuesState = cuesState.map((c) => ({
        ...c,
        text: String(c.text || "").replace(re, sug.target_text),
      }));
      setUnsavedChanges(true);
    }
    rsiSuggestions = rsiSuggestions.filter((s) => s.rule_id !== sug.rule_id);
    renderPanel();

    // Fire-and-forget feedback to RSI service (fail-open)
    fetch(`${RSI_API_BASE}/api/v1/rsi/feedback`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        rule_id: sug.rule_id,
        decision,
        force_verify: false,
        source_app: "a2ui_canvas",
      }),
    }).catch(() => {});
  }

  function rsiAutoLearnOnSave(originalVtt, correctedVtt, docId) {
    // Non-blocking, fire-and-forget; fails silently if rsi-service is offline
    fetch(`${RSI_API_BASE}/api/v1/rsi/learn`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        format: "vtt",
        original_text: originalVtt,
        corrected_text: correctedVtt,
        profile: "global_malay_dialects",
        source_app: "a2ui_canvas",
        document_id: docId ? String(docId) : null,
      }),
    }).catch(() => {});

    // Compute cue-level edit rate safely (guard against total_cues === 0)
    const extractCueLines = (vtt) =>
      String(vtt || "")
        .split(/\r?\n/)
        .map((l) => l.trim())
        .filter((l) => l && l !== "WEBVTT" && !/^\d+$/.test(l) && !l.includes("-->"));
    const origCues = extractCueLines(originalVtt);
    const corrCues = extractCueLines(correctedVtt);
    const totalCues = Math.max(origCues.length, corrCues.length);
    if (totalCues > 0) {
      let editedCues = 0;
      for (let i = 0; i < totalCues; i += 1) {
        if ((origCues[i] || "") !== (corrCues[i] || "")) editedCues += 1;
      }
      const editRatePct = Number(((editedCues / totalCues) * 100).toFixed(2));
      fetch(`${RSI_API_BASE}/api/v1/rsi/telemetry`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          event_type: "canvas_edit_rate",
          source_app: "a2ui_canvas",
          document_id: docId ? String(docId) : null,
          metrics: {
            edited_cues: editedCues,
            total_cues: totalCues,
            edit_rate_pct: editRatePct,
          },
        }),
      }).catch(() => {});
    }
  }

  async function fetchRsiKamusData() {
    rsiKamusLoading = true;
    rsiKamusError = "";
    renderRsiKamusDrawer();
    try {
      const params = new URLSearchParams();
      if (rsiKamusFilterStatus !== "all") params.set("status", rsiKamusFilterStatus);
      if (rsiKamusFilterProfile !== "all") params.set("profile", rsiKamusFilterProfile);
      if (rsiKamusSearch.trim()) params.set("search", rsiKamusSearch.trim());

      const [statsResp, rulesResp, goldenResp] = await Promise.all([
        fetch(`${RSI_API_BASE}/api/v1/rsi/stats`),
        fetch(`${RSI_API_BASE}/api/v1/rsi/rules?${params.toString()}`),
        fetch(`${RSI_API_BASE}/api/v1/rsi/golden-set`),
      ]);
      if (!statsResp.ok || !rulesResp.ok) throw new Error("HTTP error");
      rsiKamusStats = await statsResp.json();
      rsiKamusRules = await rulesResp.json();
      rsiKamusGoldenSet = goldenResp.ok ? await goldenResp.json() : [];
    } catch (_err) {
      rsiKamusError = t("rsiOfflineNotice");
    } finally {
      rsiKamusLoading = false;
      renderRsiKamusDrawer();
    }
  }

  function truncateRsiLabel(str, maxLen = 48) {
    const clean = String(str || "").replace(/\s+/g, " ").trim();
    if (clean.length <= maxLen) return clean;
    return `${clean.slice(0, maxLen - 1).trimEnd()}…`;
  }

  function clearRsiPendingDelete(shouldRender = false) {
    if (rsiPendingDeleteTimer) {
      clearTimeout(rsiPendingDeleteTimer);
      rsiPendingDeleteTimer = null;
    }
    const hadPending = rsiPendingDeleteKey !== null;
    rsiPendingDeleteKey = null;
    if (shouldRender && hadPending && isRsiKamusOpen) {
      renderRsiKamusDrawer();
    }
  }

  function armRsiPendingDelete(key) {
    if (rsiDeletingKey) return;
    if (rsiPendingDeleteTimer) {
      clearTimeout(rsiPendingDeleteTimer);
      rsiPendingDeleteTimer = null;
    }
    rsiPendingDeleteKey = key;
    rsiPendingDeleteTimer = setTimeout(() => {
      rsiPendingDeleteTimer = null;
      if (rsiPendingDeleteKey === key && !rsiDeletingKey) {
        rsiPendingDeleteKey = null;
        if (isRsiKamusOpen) renderRsiKamusDrawer();
      }
    }, 5000);
    if (isRsiKamusOpen) renderRsiKamusDrawer();
  }

  function clearRsiUndoState(shouldRender = false) {
    if (rsiUndoTimer) {
      clearTimeout(rsiUndoTimer);
      rsiUndoTimer = null;
    }
    const hadUndo = rsiUndoState !== null;
    rsiUndoState = null;
    if (shouldRender && hadUndo && isRsiKamusOpen) {
      renderRsiKamusDrawer();
    }
  }

  function scheduleRsiUndoDismiss() {
    if (rsiUndoTimer) {
      clearTimeout(rsiUndoTimer);
      rsiUndoTimer = null;
    }
    rsiUndoTimer = setTimeout(() => {
      rsiUndoTimer = null;
      if (rsiUndoState && !rsiUndoState.restoring) {
        rsiUndoState = null;
        if (isRsiKamusOpen) renderRsiKamusDrawer();
      }
    }, 8000);
  }

  function onRsiKamusKeydown(ev) {
    if (ev.key === "Escape" && isRsiKamusOpen && rsiPendingDeleteKey && !rsiDeletingKey) {
      ev.preventDefault();
      ev.stopImmediatePropagation();
      clearRsiPendingDelete(true);
    }
  }

  async function executeRsiDelete(kind, item) {
    const key = `${kind}:${item.id}`;
    if (rsiDeletingKey) return;

    let snapshot;
    let label;
    let url;
    if (kind === "rule") {
      snapshot = {
        source_text: item.source_text,
        target_text: item.target_text,
        profile: item.profile || "global_malay_dialects",
        category: item.category || "dialect",
        is_regex: Boolean(item.is_regex),
        case_sensitive: Boolean(item.case_sensitive),
        status: item.status || "verified",
        confidence: typeof item.confidence === "number" ? item.confidence : 0.95,
        requires_context: Boolean(item.requires_context),
        context_threshold: typeof item.context_threshold === "number" ? item.context_threshold : 0.62,
      };
      label = truncateRsiLabel(`${item.source_text} → ${item.target_text}`);
      url = `${RSI_API_BASE}/api/v1/rsi/rules/${item.id}`;
    } else {
      snapshot = {
        text: item.text,
        profile: item.profile || "global_malay_dialects",
        notes: item.notes || "",
        source_app: item.source_app || "rsi_kamus",
      };
      label = truncateRsiLabel(item.text);
      url = `${RSI_API_BASE}/api/v1/rsi/golden-set/${item.id}`;
    }

    if (rsiPendingDeleteTimer) {
      clearTimeout(rsiPendingDeleteTimer);
      rsiPendingDeleteTimer = null;
    }
    rsiDeletingKey = key;
    rsiKamusError = "";
    renderRsiKamusDrawer();

    try {
      const resp = await fetch(url, { method: "DELETE" });
      if (!resp.ok) throw new Error(`HTTP ${resp.status}`);
      rsiDeletingKey = null;
      rsiPendingDeleteKey = null;
      rsiUndoState = { kind, snapshot, label, restoring: false, error: "" };
      scheduleRsiUndoDismiss();
      await fetchRsiKamusData();
    } catch (_err) {
      rsiDeletingKey = null;
      rsiPendingDeleteKey = null;
      rsiKamusError = t("rsiDeleteFailed");
      renderRsiKamusDrawer();
    }
  }

  async function executeRsiUndo() {
    if (!rsiUndoState || rsiUndoState.restoring) return;
    if (rsiUndoTimer) {
      clearTimeout(rsiUndoTimer);
      rsiUndoTimer = null;
    }
    rsiUndoState.restoring = true;
    rsiUndoState.error = "";
    renderRsiKamusDrawer();

    const url =
      rsiUndoState.kind === "rule"
        ? `${RSI_API_BASE}/api/v1/rsi/rules`
        : `${RSI_API_BASE}/api/v1/rsi/golden-set`;
    try {
      const resp = await fetch(url, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(rsiUndoState.snapshot),
      });
      if (!resp.ok) throw new Error(`HTTP ${resp.status}`);
      clearRsiUndoState(false);
      await fetchRsiKamusData();
    } catch (_err) {
      if (rsiUndoState) {
        rsiUndoState.restoring = false;
        rsiUndoState.error = t("rsiUndoFailed");
        scheduleRsiUndoDismiss();
      }
      renderRsiKamusDrawer();
    }
  }

  function createRsiDeleteControls(kind, item) {
    const key = `${kind}:${item.id}`;
    const isConfirming = rsiPendingDeleteKey === key || rsiDeletingKey === key;
    const isDeleting = rsiDeletingKey === key;
    const wrap = document.createElement("span");
    wrap.style.display = "inline-flex";
    wrap.style.gap = "4px";
    wrap.style.alignItems = "center";

    if (isConfirming) {
      const confirmBtn = document.createElement("button");
      confirmBtn.type = "button";
      confirmBtn.className = "rsi-chip-btn rsi-chip-confirm";
      confirmBtn.textContent = isDeleting ? t("rsiDeleting") : t("rsiConfirmDelete");
      confirmBtn.disabled = isDeleting;
      confirmBtn.onclick = () => executeRsiDelete(kind, item);

      const cancelBtn = document.createElement("button");
      cancelBtn.type = "button";
      cancelBtn.className = "rsi-chip-btn rsi-chip-cancel";
      cancelBtn.textContent = t("rsiCancelDelete");
      cancelBtn.disabled = isDeleting;
      cancelBtn.onclick = () => clearRsiPendingDelete(true);

      wrap.append(confirmBtn, cancelBtn);
    } else {
      const delBtn = document.createElement("button");
      delBtn.type = "button";
      delBtn.className = "rsi-chip-btn rsi-chip-reject";
      delBtn.textContent = t("rsiDelete");
      delBtn.disabled = Boolean(rsiDeletingKey);
      delBtn.onclick = () => armRsiPendingDelete(key);
      wrap.appendChild(delBtn);
    }
    return wrap;
  }

  function buildRsiUndoBar() {
    if (!rsiUndoState) return null;
    const bar = document.createElement("div");
    bar.className = `rsi-undo-bar${rsiUndoState.error ? " rsi-undo-error" : ""}`;
    bar.setAttribute("role", "status");

    const textCol = document.createElement("div");
    textCol.className = "rsi-undo-text";
    const msg = document.createElement("div");
    msg.textContent = t("rsiDeletedNotice", { label: rsiUndoState.label });
    textCol.appendChild(msg);
    if (rsiUndoState.error) {
      const errLine = document.createElement("div");
      errLine.className = "rsi-undo-err-msg";
      errLine.textContent = rsiUndoState.error;
      textCol.appendChild(errLine);
    }

    const undoBtn = document.createElement("button");
    undoBtn.type = "button";
    undoBtn.className = "rsi-undo-btn";
    undoBtn.textContent = rsiUndoState.restoring ? t("rsiRestoring") : t("rsiUndoDelete");
    undoBtn.disabled = Boolean(rsiUndoState.restoring);
    undoBtn.onclick = () => executeRsiUndo();

    bar.append(textCol, undoBtn);
    return bar;
  }

  function openRsiKamusDrawer() {
    ensureRsiStyles();
    isRsiKamusOpen = true;
    if (!rsiKamusKeydownBound) {
      window.addEventListener("keydown", onRsiKamusKeydown);
      rsiKamusKeydownBound = true;
    }
    renderRsiKamusDrawer();
    fetchRsiKamusData();
  }

  function closeRsiKamusDrawer() {
    isRsiKamusOpen = false;
    if (rsiKamusKeydownBound) {
      window.removeEventListener("keydown", onRsiKamusKeydown);
      rsiKamusKeydownBound = false;
    }
    clearRsiPendingDelete(false);
    clearRsiUndoState(false);
    rsiDeletingKey = null;
    const existing = document.getElementById("plaud-rsi-kamus-backdrop");
    if (existing) existing.remove();
  }

  function renderRsiKamusDrawer() {
    let backdrop = document.getElementById("plaud-rsi-kamus-backdrop");
    if (!isRsiKamusOpen) {
      if (backdrop) backdrop.remove();
      return;
    }
    const prevBody = backdrop ? backdrop.querySelector(".rsi-kamus-body") : null;
    const prevScrollTop = prevBody ? prevBody.scrollTop : 0;
    if (!backdrop) {
      backdrop = document.createElement("div");
      backdrop.id = "plaud-rsi-kamus-backdrop";
      backdrop.onclick = (ev) => {
        if (ev.target === backdrop) closeRsiKamusDrawer();
      };
      document.body.appendChild(backdrop);
    }
    backdrop.textContent = "";

    const drawer = document.createElement("div");
    drawer.id = "plaud-rsi-kamus-drawer";

    const head = document.createElement("div");
    head.className = "rsi-kamus-head";
    const title = document.createElement("h3");
    title.textContent = t("rsiKamusTitle");
    const closeBtn = document.createElement("button");
    closeBtn.type = "button";
    closeBtn.className = "a2ui-btn a2ui-btn-secondary";
    closeBtn.style.padding = "4px 10px";
    closeBtn.textContent = t("close");
    closeBtn.onclick = closeRsiKamusDrawer;
    head.append(title, closeBtn);

    const body = document.createElement("div");
    body.className = "rsi-kamus-body";

    if (rsiKamusError) {
      const errEl = document.createElement("div");
      errEl.className = "rsi-offline-notice";
      errEl.textContent = rsiKamusError;
      body.appendChild(errEl);
    }

    // 1. Growth Stats Header
    const kpiGrid = document.createElement("div");
    kpiGrid.className = "rsi-kpi-grid";
    kpiGrid.style.gridTemplateColumns = "repeat(5, 1fr)";
    const kpis = [
      { lbl: t("rsiVerified"), val: rsiKamusStats?.verified ?? "-" },
      { lbl: t("rsiCandidates"), val: rsiKamusStats?.candidates ?? "-" },
      { lbl: t("rsiBlocked"), val: rsiKamusStats?.blocked ?? "-" },
      { lbl: t("rsiLearningEvents"), val: rsiKamusStats?.learning_events ?? "-" },
      { lbl: t("rsiGoldenSetCount"), val: rsiKamusStats?.golden_set_count ?? "-" },
    ];
    kpis.forEach((k) => {
      const card = document.createElement("div");
      card.className = "rsi-kpi-card";
      const v = document.createElement("div");
      v.className = "rsi-kpi-val";
      v.textContent = String(k.val);
      const l = document.createElement("div");
      l.className = "rsi-kpi-lbl";
      l.textContent = k.lbl;
      card.append(v, l);
      kpiGrid.appendChild(card);
    });
    body.appendChild(kpiGrid);

    // 1b. RSL <-> RSI Growth & Guardrail Proof Row
    const proofGrid = document.createElement("div");
    proofGrid.className = "rsi-kpi-grid";
    proofGrid.style.gridTemplateColumns = "repeat(4, 1fr)";
    proofGrid.style.marginTop = "6px";
    const trendVal = rsiKamusStats?.edit_rate_trend_pct;
    const trendDisplay =
      typeof trendVal === "number" && Number.isFinite(trendVal)
        ? `${trendVal > 0 ? "+" : ""}${trendVal}%`
        : "—";
    const proofKpis = [
      { lbl: t("rsiEditReduction"), val: trendDisplay },
      { lbl: t("rsiAutoGolden"), val: rsiKamusStats?.auto_golden_count ?? "-" },
      { lbl: t("rsiThresholdTunes"), val: rsiKamusStats?.threshold_tuning_count ?? "-" },
      { lbl: t("rsiHallucinationsBlocked"), val: rsiKamusStats?.grounding_blocked_total ?? "-" },
    ];
    proofKpis.forEach((k) => {
      const card = document.createElement("div");
      card.className = "rsi-kpi-card";
      const v = document.createElement("div");
      v.className = "rsi-kpi-val";
      v.textContent = String(k.val);
      const l = document.createElement("div");
      l.className = "rsi-kpi-lbl";
      l.textContent = k.lbl;
      card.append(v, l);
      proofGrid.appendChild(card);
    });
    body.appendChild(proofGrid);

    // Tab Toggle: Rules | Golden Set
    const tabBar = document.createElement("div");
    tabBar.className = "rsi-filter-bar";
    [
      { id: "rules", lbl: t("rsiTabRules") },
      { id: "golden", lbl: `${t("rsiTabGoldenSet")} (${rsiKamusGoldenSet.length})` },
    ].forEach((tab) => {
      const tb = document.createElement("button");
      tb.type = "button";
      tb.className = `rsi-pill${rsiKamusTab === tab.id ? " active" : ""}`;
      tb.textContent = tab.lbl;
      tb.onclick = () => {
        if (rsiKamusTab !== tab.id) {
          clearRsiPendingDelete(false);
        }
        rsiKamusTab = tab.id;
        renderRsiKamusDrawer();
      };
      tabBar.appendChild(tb);
    });
    body.appendChild(tabBar);

    const undoBar = buildRsiUndoBar();
    if (undoBar) body.appendChild(undoBar);

    if (rsiKamusTab === "golden") {
      const gForm = document.createElement("form");
      gForm.className = "rsi-add-form";
      const gText = document.createElement("input");
      gText.className = "rsi-input";
      gText.placeholder = t("rsiGoldenAddPlaceholder");
      gText.required = true;
      const gRow = document.createElement("div");
      gRow.className = "rsi-filter-bar";
      const gProf = document.createElement("select");
      gProf.className = "rsi-select";
      ["global_malay_dialects", "ocr_visual_fixes", "org_jargon"].forEach((p) => {
        const opt = document.createElement("option");
        opt.value = p;
        opt.textContent = p;
        gProf.appendChild(opt);
      });
      const gNotes = document.createElement("input");
      gNotes.className = "rsi-input";
      gNotes.style.flex = "1";
      gNotes.placeholder = t("rsiGoldenNotesPlaceholder");
      const gSubmit = document.createElement("button");
      gSubmit.type = "submit";
      gSubmit.className = "a2ui-btn a2ui-btn-primary";
      gSubmit.style.padding = "5px 10px";
      gSubmit.style.fontSize = "12px";
      gSubmit.textContent = t("rsiGoldenAddBtn");
      gRow.append(gProf, gNotes, gSubmit);
      gForm.onsubmit = async (ev) => {
        ev.preventDefault();
        const text = gText.value.trim();
        if (!text) return;
        await fetch(`${RSI_API_BASE}/api/v1/rsi/golden-set`, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ text, profile: gProf.value, notes: gNotes.value.trim(), source_app: "rsi_kamus" }),
        }).catch(() => {});
        gText.value = "";
        gNotes.value = "";
        fetchRsiKamusData();
      };
      gForm.append(gText, gRow);
      body.appendChild(gForm);

      const gList = document.createElement("div");
      gList.className = "rsi-rules-list";
      if (!rsiKamusGoldenSet.length) {
        const em = document.createElement("div");
        em.style.color = "#a3a3a3";
        em.style.fontSize = "12px";
        em.textContent = t("rsiGoldenEmpty");
        gList.appendChild(em);
      } else {
        rsiKamusGoldenSet.forEach((g) => {
          const row = document.createElement("div");
          row.className = "rsi-rule-row";
          const main = document.createElement("div");
          main.className = "rsi-rule-main";
          const txt = document.createElement("div");
          txt.className = "rsi-rule-pair";
          txt.textContent = g.text;
          const meta = document.createElement("div");
          meta.className = "rsi-rule-meta";
          meta.textContent = `${g.profile}${g.notes ? ` · ${g.notes}` : ""}`;
          main.append(txt, meta);
          const delCtrl = createRsiDeleteControls("golden", g);
          row.append(main, delCtrl);
          gList.appendChild(row);
        });
      }
      body.appendChild(gList);
      drawer.append(head, body);
      backdrop.appendChild(drawer);
      body.scrollTop = prevScrollTop;
      return;
    }

    // 2. Quick Add Rule Form
    const addForm = document.createElement("form");
    addForm.className = "rsi-add-form";
    const addHeading = document.createElement("div");
    addHeading.style.fontWeight = "600";
    addHeading.style.fontSize = "12px";
    addHeading.textContent = t("rsiAddRuleHeading");

    const row1 = document.createElement("div");
    row1.className = "rsi-add-row";
    const srcInp = document.createElement("input");
    srcInp.className = "rsi-input";
    srcInp.placeholder = t("rsiSourcePlaceholder");
    srcInp.required = true;
    const tgtInp = document.createElement("input");
    tgtInp.className = "rsi-input";
    tgtInp.placeholder = t("rsiTargetPlaceholder");
    tgtInp.required = true;
    row1.append(srcInp, tgtInp);

    const row2 = document.createElement("div");
    row2.className = "rsi-filter-bar";
    const profSel = document.createElement("select");
    profSel.className = "rsi-select";
    ["global_malay_dialects", "ocr_visual_fixes", "org_jargon"].forEach((p) => {
      const opt = document.createElement("option");
      opt.value = p;
      opt.textContent = p;
      profSel.appendChild(opt);
    });
    const catInp = document.createElement("input");
    catInp.className = "rsi-input";
    catInp.style.flex = "1";
    catInp.placeholder = t("rsiCategoryPlaceholder");
    catInp.value = "dialect";
    const stSel = document.createElement("select");
    stSel.className = "rsi-select";
    ["verified", "candidate"].forEach((s) => {
      const opt = document.createElement("option");
      opt.value = s;
      opt.textContent = s;
      stSel.appendChild(opt);
    });
    const addSubmit = document.createElement("button");
    addSubmit.type = "submit";
    addSubmit.className = "a2ui-btn a2ui-btn-primary";
    addSubmit.style.padding = "5px 10px";
    addSubmit.style.fontSize = "12px";
    addSubmit.textContent = t("rsiAddRuleBtn");
    row2.append(profSel, catInp, stSel, addSubmit);

    addForm.onsubmit = async (ev) => {
      ev.preventDefault();
      const source_text = srcInp.value.trim();
      const target_text = tgtInp.value.trim();
      if (!source_text || !target_text) return;
      try {
        const resp = await fetch(`${RSI_API_BASE}/api/v1/rsi/rules`, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            source_text,
            target_text,
            profile: profSel.value,
            category: catInp.value.trim() || "dialect",
            status: stSel.value,
          }),
        });
        if (resp.ok) {
          srcInp.value = "";
          tgtInp.value = "";
          fetchRsiKamusData();
        }
      } catch (_err) {
        rsiKamusError = t("rsiOfflineNotice");
        renderRsiKamusDrawer();
      }
    };
    addForm.append(addHeading, row1, row2);
    body.appendChild(addForm);

    // 3. Filters Bar
    const filterBar = document.createElement("div");
    filterBar.className = "rsi-filter-bar";
    [
      { id: "all", lbl: t("rsiAll") },
      { id: "verified", lbl: t("rsiVerified") },
      { id: "candidate", lbl: t("rsiCandidates") },
      { id: "blocked", lbl: t("rsiBlocked") },
    ].forEach((pill) => {
      const btn = document.createElement("button");
      btn.type = "button";
      btn.className = `rsi-pill${rsiKamusFilterStatus === pill.id ? " active" : ""}`;
      btn.textContent = pill.lbl;
      btn.onclick = () => {
        rsiKamusFilterStatus = pill.id;
        fetchRsiKamusData();
      };
      filterBar.appendChild(btn);
    });

    const filterProf = document.createElement("select");
    filterProf.className = "rsi-select";
    [
      { id: "all", lbl: t("rsiAll") },
      { id: "global_malay_dialects", lbl: "global_malay_dialects" },
      { id: "ocr_visual_fixes", lbl: "ocr_visual_fixes" },
      { id: "org_jargon", lbl: "org_jargon" },
    ].forEach((p) => {
      const opt = document.createElement("option");
      opt.value = p.id;
      opt.textContent = p.lbl;
      if (rsiKamusFilterProfile === p.id) opt.selected = true;
      filterProf.appendChild(opt);
    });
    filterProf.onchange = () => {
      rsiKamusFilterProfile = filterProf.value;
      fetchRsiKamusData();
    };

    const searchInp = document.createElement("input");
    searchInp.className = "rsi-input";
    searchInp.style.flex = "1";
    searchInp.placeholder = t("rsiSearchPlaceholder");
    searchInp.value = rsiKamusSearch;
    searchInp.onkeydown = (ev) => {
      if (ev.key === "Enter") {
        rsiKamusSearch = searchInp.value;
        fetchRsiKamusData();
      }
    };
    filterBar.append(filterProf, searchInp);
    body.appendChild(filterBar);

    // 4. Rules List
    const listEl = document.createElement("div");
    listEl.className = "rsi-rules-list";
    if (rsiKamusLoading) {
      const ld = document.createElement("div");
      ld.style.color = "#a3a3a3";
      ld.style.fontSize = "12px";
      ld.textContent = t("glossaryLoading");
      listEl.appendChild(ld);
    } else if (!rsiKamusRules || rsiKamusRules.length === 0) {
      const empty = document.createElement("div");
      empty.style.color = "#a3a3a3";
      empty.style.fontSize = "12px";
      empty.textContent = t("rsiNoRules");
      listEl.appendChild(empty);
    } else {
      rsiKamusRules.forEach((rule) => {
        const row = document.createElement("div");
        row.className = "rsi-rule-row";

        const main = document.createElement("div");
        main.className = "rsi-rule-main";

        const pair = document.createElement("div");
        pair.className = "rsi-rule-pair";
        const badge = document.createElement("span");
        badge.className = `rsi-status-badge rsi-badge-${rule.status}`;
        badge.textContent = rule.status;
        const txt = document.createElement("span");
        txt.textContent = `${rule.source_text} → ${rule.target_text}`;
        pair.append(badge, txt);

        if (rule.last_replay_status === "passed") {
          const rb = document.createElement("span");
          rb.className = "rsi-status-badge rsi-badge-verified";
          rb.style.marginLeft = "6px";
          rb.textContent = t("rsiReplayPassed");
          pair.appendChild(rb);
        } else if (rule.last_replay_status === "failed") {
          const conflicts = Array.isArray(rule.last_replay_conflicts) ? rule.last_replay_conflicts : [];
          const rb = document.createElement("span");
          rb.className = "rsi-status-badge rsi-badge-blocked";
          rb.style.marginLeft = "6px";
          rb.textContent = t("rsiReplayBlocked", { count: conflicts.length });
          pair.appendChild(rb);
        }

        const meta = document.createElement("div");
        meta.className = "rsi-rule-meta";
        meta.textContent = `${rule.profile} · ${rule.category} · conf ${(Number(rule.confidence) || 0).toFixed(2)} · ev ${rule.evidence_count}`;
        main.append(pair, meta);

        const activeConflicts = rsiReplayConflictByRule[rule.id] || (rule.last_replay_status === "failed" ? rule.last_replay_conflicts : null);
        if (Array.isArray(activeConflicts) && activeConflicts.length > 0) {
          const cBox = document.createElement("div");
          cBox.style.marginTop = "4px";
          cBox.style.fontSize = "11px";
          cBox.style.color = "#fca5a5";
          cBox.textContent = `Conflict: "${activeConflicts[0].original_text}" → "${activeConflicts[0].mutated_text}"`;
          main.appendChild(cBox);
        }

        const acts = document.createElement("div");
        acts.className = "rsi-rule-actions";

        const replayBtn = document.createElement("button");
        replayBtn.type = "button";
        replayBtn.className = "rsi-chip-btn";
        replayBtn.style.background = "#262626";
        replayBtn.style.color = "#d4d4d4";
        replayBtn.textContent = t("rsiReplayBtn");
        replayBtn.onclick = async () => {
          const r = await fetch(`${RSI_API_BASE}/api/v1/rsi/rules/${rule.id}/replay`, { method: "POST" }).catch(() => null);
          if (r && r.ok) {
            const rdata = await r.json();
            rsiReplayConflictByRule[rule.id] = rdata.passed ? [] : rdata.conflicts || [];
          }
          fetchRsiKamusData();
        };
        acts.appendChild(replayBtn);

        if (rule.status === "candidate") {
          const appBtn = document.createElement("button");
          appBtn.type = "button";
          appBtn.className = "rsi-chip-btn rsi-chip-accept";
          appBtn.textContent = t("rsiApprove");
          appBtn.onclick = async () => {
            const r = await fetch(`${RSI_API_BASE}/api/v1/rsi/feedback`, {
              method: "POST",
              headers: { "Content-Type": "application/json" },
              body: JSON.stringify({
                rule_id: rule.id,
                decision: "accept",
                force_verify: true,
                source_app: "rsi_kamus",
              }),
            }).catch(() => null);
            if (r && r.ok) {
              const rdata = await r.json();
              if (rdata.replay_blocked) {
                rsiReplayConflictByRule[rule.id] = rdata.conflicts || [];
              } else {
                delete rsiReplayConflictByRule[rule.id];
              }
            }
            fetchRsiKamusData();
          };
          acts.appendChild(appBtn);

          if (Array.isArray(activeConflicts) && activeConflicts.length > 0) {
            const forceBtn = document.createElement("button");
            forceBtn.type = "button";
            forceBtn.className = "rsi-chip-btn";
            forceBtn.style.background = "#92400e";
            forceBtn.style.color = "#fef3c7";
            forceBtn.textContent = t("rsiForceApprove");
            forceBtn.onclick = async () => {
              await fetch(`${RSI_API_BASE}/api/v1/rsi/feedback`, {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify({
                  rule_id: rule.id,
                  decision: "accept",
                  force_verify: true,
                  override_replay: true,
                  source_app: "rsi_kamus",
                }),
              }).catch(() => {});
              delete rsiReplayConflictByRule[rule.id];
              fetchRsiKamusData();
            };
            acts.appendChild(forceBtn);
          }

          const blkBtn = document.createElement("button");
          blkBtn.type = "button";
          blkBtn.className = "rsi-chip-btn rsi-chip-reject";
          blkBtn.textContent = t("rsiBlock");
          blkBtn.onclick = async () => {
            await fetch(`${RSI_API_BASE}/api/v1/rsi/feedback`, {
              method: "POST",
              headers: { "Content-Type": "application/json" },
              body: JSON.stringify({
                rule_id: rule.id,
                decision: "reject",
                source_app: "rsi_kamus",
              }),
            }).catch(() => {});
            fetchRsiKamusData();
          };
          acts.appendChild(blkBtn);
        } else {
          const toggleBtn = document.createElement("button");
          toggleBtn.type = "button";
          toggleBtn.className = "rsi-chip-btn";
          toggleBtn.style.background = "#333";
          toggleBtn.style.color = "#e5e5e5";
          const nextStatus = rule.status === "verified" ? "blocked" : "verified";
          toggleBtn.textContent = nextStatus === "blocked" ? t("rsiBlock") : t("rsiApprove");
          toggleBtn.onclick = async () => {
            await fetch(`${RSI_API_BASE}/api/v1/rsi/rules/${rule.id}`, {
              method: "PATCH",
              headers: { "Content-Type": "application/json" },
              body: JSON.stringify({ status: nextStatus }),
            }).catch(() => {});
            fetchRsiKamusData();
          };
          const delCtrl = createRsiDeleteControls("rule", rule);
          acts.append(toggleBtn, delCtrl);
        }

        row.append(main, acts);
        listEl.appendChild(row);
      });
    }
    body.appendChild(listEl);

    drawer.append(head, body);
    backdrop.appendChild(drawer);
    body.scrollTop = prevScrollTop;
  }

  // ---------------------------------------------------------------------------
  // Past Meeting References (Nextcloud RAG) Slide-Over Side Panel
  // ---------------------------------------------------------------------------
  function ensureRagRefStyles() {
    if (document.getElementById("plaud-rag-ref-styles")) return;
    const style = document.createElement("style");
    style.id = "plaud-rag-ref-styles";
    style.textContent = `
      .rag-ref-topic-list {
        margin: 4px 0 10px 18px;
        padding: 0;
        font-size: 12.5px;
        line-height: 1.5;
      }
      .rag-ref-topic-item {
        margin-bottom: 6px;
      }
      .rag-ref-topic-title {
        font-weight: 600;
        color: var(--plaud-text, #f5f5f5);
      }
      .rag-ref-subpoints {
        margin: 3px 0 4px 16px;
        padding: 0;
        color: var(--plaud-text-muted, #bdbdbd);
        font-size: 12px;
        line-height: 1.45;
      }
      .rag-ref-item-row {
        display: inline-flex;
        align-items: flex-start;
        gap: 6px;
        width: 100%;
        justify-content: space-between;
      }
      .rag-ref-trigger-btn {
        flex-shrink: 0;
        background: transparent;
        border: 1px solid rgba(255, 255, 255, 0.14);
        border-radius: 6px;
        color: var(--plaud-text-muted, #bdbdbd);
        font-size: 11px;
        line-height: 1;
        padding: 3px 6px;
        cursor: pointer;
        opacity: 0.72;
        transition: opacity 0.15s ease, background 0.15s ease, border-color 0.15s ease;
      }
      .rag-ref-trigger-btn:hover,
      .rag-ref-trigger-btn:focus-visible {
        opacity: 1;
        background: rgba(255, 255, 255, 0.08);
        border-color: rgba(255, 255, 255, 0.32);
        outline: none;
      }
      #plaud-rag-ref-backdrop {
        position: fixed;
        inset: 0;
        background: rgba(0, 0, 0, 0.55);
        z-index: 100060;
        display: flex;
        justify-content: flex-end;
      }
      #plaud-rag-ref-drawer {
        width: min(460px, 94vw);
        height: 100vh;
        background: #171717;
        color: #e5e5e5;
        border-left: 1px solid #2f2f2f;
        display: flex;
        flex-direction: column;
        box-shadow: -8px 0 24px rgba(0, 0, 0, 0.45);
        font-family: inherit;
      }
      .rag-ref-head {
        display: flex;
        align-items: center;
        justify-content: space-between;
        gap: 10px;
        padding: 14px 16px;
        border-bottom: 1px solid #2f2f2f;
      }
      .rag-ref-head h3 {
        margin: 0;
        font-size: 14.5px;
        font-weight: 600;
        color: #f5f5f5;
      }
      .rag-ref-search-bar {
        display: flex;
        gap: 8px;
        padding: 12px 16px;
        border-bottom: 1px solid #262626;
        background: #1c1c1c;
      }
      .rag-ref-search-input {
        flex: 1;
        min-width: 0;
        background: #242424;
        color: #f5f5f5;
        border: 1px solid #3a3a3a;
        border-radius: 7px;
        padding: 7px 10px;
        font-size: 12.5px;
        outline: none;
      }
      .rag-ref-search-input:focus {
        border-color: #6b7280;
      }
      .rag-ref-body {
        flex: 1;
        overflow-y: auto;
        padding: 14px 16px;
        display: flex;
        flex-direction: column;
        gap: 10px;
      }
      .rag-ref-card {
        background: #212121;
        border: 1px solid #2f2f2f;
        border-radius: 10px;
        padding: 12px;
        display: flex;
        flex-direction: column;
        gap: 8px;
      }
      .rag-ref-card-head {
        display: flex;
        align-items: flex-start;
        justify-content: space-between;
        gap: 8px;
      }
      .rag-ref-filename {
        font-size: 13px;
        font-weight: 600;
        color: #f5f5f5;
        word-break: break-word;
        line-height: 1.35;
      }
      .rag-ref-score-badge {
        flex-shrink: 0;
        font-size: 11px;
        font-weight: 600;
        padding: 2px 8px;
        border-radius: 999px;
        background: rgba(34, 197, 94, 0.16);
        color: #86efac;
        border: 1px solid rgba(34, 197, 94, 0.35);
      }
      .rag-ref-snippet {
        font-size: 12.25px;
        color: #c7c7c7;
        line-height: 1.5;
        margin: 0;
        white-space: pre-wrap;
        word-break: break-word;
      }
      .rag-ref-card-foot {
        display: flex;
        justify-content: flex-end;
      }
      .rag-ref-state-box {
        background: #212121;
        border: 1px solid #2f2f2f;
        border-radius: 10px;
        padding: 18px 14px;
        text-align: center;
        font-size: 12.5px;
        color: #a3a3a3;
        line-height: 1.5;
      }
      .rag-ref-state-box.offline {
        border-color: rgba(245, 158, 11, 0.4);
        background: rgba(245, 158, 11, 0.08);
        color: #fde68a;
      }
    `;
    document.head.appendChild(style);
  }

  function cleanMeetingQueryFromFilename(filename) {
    const raw = String(filename || "").trim();
    if (!raw) return "";
    const base = raw.split(/[\\/]/).pop() || raw;
    let stem = (stripUuidPrefix(base) || base).replace(/\.[a-z0-9]{2,5}$/i, "");
    stem = stem.replace(/^(?:minit[_\s-]*mesyuarat|transkrip|minutes|transcript)[_\s-]*/i, "");
    stem = stem.replace(/[_\s-]+[0-9a-f]{6,12}$/i, "");
    return stem.replace(/[_-]+/g, " ").replace(/\s+/g, " ").trim();
  }

  function getCurrentCanvasExcludeFilename() {
    if (activePanelView === "pdf" && currentPdfFilename) {
      return currentPdfFilename;
    }
    const dm = currentSurface?.dataModel || {};
    if (dm.pdf_download_url) {
      try {
        const u = new URL(dm.pdf_download_url, API_BASE);
        const seg = decodeURIComponent((u.pathname || "").split("/").pop() || "");
        if (seg) return seg;
      } catch {}
    }
    return String(dm.vtt_filename || dm.source_filename || "").trim();
  }

  function onRagRefKeydown(ev) {
    if (ev.key === "Escape" && isRagRefOpen) {
      ev.preventDefault();
      closeRagRefPanel();
    }
  }

  function openRagRefPanel(initialQuery, excludeOverride = "") {
    ensureRagRefStyles();
    isRagRefOpen = true;
    ragRefQuery = String(initialQuery || "").trim();
    ragRefExcludeOverride = String(excludeOverride || "").trim();
    ragRefResults = [];
    ragRefAvailable = true;
    ragRefSearched = false;
    if (!ragRefKeydownBound) {
      window.addEventListener("keydown", onRagRefKeydown);
      ragRefKeydownBound = true;
    }
    renderRagRefPanel();
    if (ragRefQuery) {
      fetchRagReferences(ragRefQuery);
    }
  }

  function closeRagRefPanel() {
    isRagRefOpen = false;
    if (ragRefAbortController) {
      try {
        ragRefAbortController.abort();
      } catch {}
      ragRefAbortController = null;
    }
    if (ragRefKeydownBound) {
      window.removeEventListener("keydown", onRagRefKeydown);
      ragRefKeydownBound = false;
    }
    const existing = document.getElementById("plaud-rag-ref-backdrop");
    if (existing) existing.remove();
  }

  async function fetchRagReferences(queryText) {
    const q = String(queryText || "").trim();
    ragRefQuery = q;
    if (!q) {
      ragRefResults = [];
      ragRefLoading = false;
      ragRefAvailable = true;
      ragRefSearched = true;
      renderRagRefPanel();
      return;
    }
    if (ragRefAbortController) {
      try {
        ragRefAbortController.abort();
      } catch {}
    }
    const controller = new AbortController();
    ragRefAbortController = controller;
    ragRefLoading = true;
    ragRefAvailable = true;
    renderRagRefPanel();

    try {
      const resp = await fetch(`${API_BASE}/api/v1/canvas/rag-references`, {
        method: "POST",
        headers: buildRagAuthHeaders(),
        body: JSON.stringify({
          query: q,
          exclude_filename: ragRefExcludeOverride || getCurrentCanvasExcludeFilename(),
          top_k: 3,
        }),
        signal: controller.signal,
      });
      if (!resp.ok) {
        ragRefAvailable = false;
        ragRefResults = [];
      } else {
        const data = await resp.json();
        ragRefAvailable = data?.available !== false;
        ragRefResults = Array.isArray(data?.results) ? data.results : [];
      }
    } catch (err) {
      if (err && err.name === "AbortError") return;
      ragRefAvailable = false;
      ragRefResults = [];
    } finally {
      if (ragRefAbortController === controller) {
        ragRefAbortController = null;
        ragRefLoading = false;
        ragRefSearched = true;
        if (isRagRefOpen) renderRagRefPanel();
      }
    }
  }

  function renderRagRefPanel() {
    let backdrop = document.getElementById("plaud-rag-ref-backdrop");
    if (!isRagRefOpen) {
      if (backdrop) backdrop.remove();
      return;
    }
    const prevBody = backdrop ? backdrop.querySelector(".rag-ref-body") : null;
    const prevScrollTop = prevBody ? prevBody.scrollTop : 0;
    const prevInput = backdrop ? backdrop.querySelector(".rag-ref-search-input") : null;
    const wasInputFocused = prevInput && document.activeElement === prevInput;
    const prevSelStart = wasInputFocused ? prevInput.selectionStart : null;
    const prevSelEnd = wasInputFocused ? prevInput.selectionEnd : null;

    if (!backdrop) {
      backdrop = document.createElement("div");
      backdrop.id = "plaud-rag-ref-backdrop";
      backdrop.onclick = (ev) => {
        if (ev.target === backdrop) closeRagRefPanel();
      };
      document.body.appendChild(backdrop);
    }
    backdrop.textContent = "";

    const drawer = document.createElement("div");
    drawer.id = "plaud-rag-ref-drawer";
    drawer.setAttribute("role", "dialog");
    drawer.setAttribute("aria-modal", "true");
    drawer.setAttribute("aria-label", t("ragRefTitle"));

    const head = document.createElement("div");
    head.className = "rag-ref-head";
    const title = document.createElement("h3");
    title.textContent = t("ragRefTitle");
    const closeBtn = document.createElement("button");
    closeBtn.type = "button";
    closeBtn.className = "a2ui-btn a2ui-btn-secondary";
    closeBtn.style.padding = "4px 10px";
    closeBtn.textContent = t("close");
    closeBtn.onclick = closeRagRefPanel;
    head.append(title, closeBtn);

    const searchBar = document.createElement("form");
    searchBar.className = "rag-ref-search-bar";
    searchBar.onsubmit = (ev) => {
      ev.preventDefault();
      fetchRagReferences(searchInput.value);
    };

    const searchInput = document.createElement("input");
    searchInput.type = "text";
    searchInput.className = "rag-ref-search-input";
    searchInput.value = ragRefQuery;
    searchInput.placeholder = t("ragRefSearchPlaceholder");
    searchInput.setAttribute("aria-label", t("ragRefQueryAria"));
    searchInput.oninput = (ev) => {
      ragRefQuery = ev.target.value;
    };

    const searchBtn = document.createElement("button");
    searchBtn.type = "submit";
    searchBtn.className = "a2ui-btn a2ui-btn-primary";
    searchBtn.style.padding = "6px 12px";
    searchBtn.disabled = ragRefLoading;
    searchBtn.textContent = t("ragRefSearchBtn");

    searchBar.append(searchInput, searchBtn);

    const body = document.createElement("div");
    body.className = "rag-ref-body";

    if (ragRefLoading) {
      const box = document.createElement("div");
      box.className = "rag-ref-state-box";
      box.textContent = t("ragRefSearching");
      body.appendChild(box);
    } else if (!ragRefAvailable) {
      const box = document.createElement("div");
      box.className = "rag-ref-state-box offline";
      box.textContent = t("ragRefOffline");
      body.appendChild(box);
    } else if (ragRefSearched && ragRefResults.length === 0) {
      const box = document.createElement("div");
      box.className = "rag-ref-state-box";
      box.textContent = t("ragRefEmpty");
      body.appendChild(box);
    } else {
      ragRefResults.forEach((item) => {
        const card = document.createElement("div");
        card.className = "rag-ref-card";

        const cardHead = document.createElement("div");
        cardHead.className = "rag-ref-card-head";

        const fnEl = document.createElement("div");
        fnEl.className = "rag-ref-filename";
        fnEl.textContent = String(item?.filename || "Minit_Mesyuarat.pdf");

        const pct = Math.max(0, Math.min(100, Math.round(Number(item?.score || 0) * 100)));
        const badge = document.createElement("span");
        badge.className = "rag-ref-score-badge";
        badge.title = `${t("ragRefMatchLabel")}: ${pct}%`;
        badge.textContent = `${pct}%`;

        cardHead.append(fnEl, badge);

        const snippetEl = document.createElement("p");
        snippetEl.className = "rag-ref-snippet";
        snippetEl.textContent = String(item?.snippet || "");

        card.append(cardHead, snippetEl);

        const rawRefFilename = String(item?.filename || "").trim().split(/[\\/]/).pop() || "";
        const directPdfUrl = rawRefFilename.toLowerCase().endsWith(".pdf")
          ? `${API_BASE}/api/v1/canvas/rag-pdf/${encodeURIComponent(rawRefFilename)}`
          : sanitizeHttpUrl(item?.pdf_url);
        if (directPdfUrl) {
          const foot = document.createElement("div");
          foot.className = "rag-ref-card-foot";
          const openLink = document.createElement("a");
          openLink.className = "a2ui-btn a2ui-btn-secondary";
          openLink.style.padding = "5px 10px";
          openLink.style.fontSize = "12px";
          openLink.href = directPdfUrl;
          openLink.target = "_blank";
          openLink.rel = "noopener noreferrer";
          setButtonIconLabel(openLink, SVG.externalLink, t("ragRefOpenPdf"));
          foot.appendChild(openLink);
          card.appendChild(foot);
        }

        body.appendChild(card);
      });
    }

    drawer.append(head, searchBar, body);
    backdrop.appendChild(drawer);
    body.scrollTop = prevScrollTop;
    if (wasInputFocused) {
      searchInput.focus();
      if (prevSelStart !== null && prevSelEnd !== null) {
        try {
          searchInput.setSelectionRange(prevSelStart, prevSelEnd);
        } catch {}
      }
    }
  }

  // ---------------------------------------------------------------------------
  // Full-Pane RAG Search (Past Meeting References) Sidebar Rail & Overlay View
  // ---------------------------------------------------------------------------
  function syncRagSearchSolidTheme(viewportEl) {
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
    ragSearchPanel.classList.toggle("plaud-q-light", !isDark);
    if (solid && ((isDark && solid.luminance < 0.5) || (!isDark && solid.luminance >= 0.5))) {
      ragSearchPanel.style.backgroundColor = solid.css;
    } else {
      ragSearchPanel.style.backgroundColor = isDark ? "#171717" : "#ffffff";
    }
  }

  function updateRagSearchPanelOffset() {
    ensureQueueResizeObserver();
    const viewportEl = findMainChatViewport();
    syncRagSearchSolidTheme(viewportEl);

    if (viewportEl) {
      const rect = viewportEl.getBoundingClientRect();
      ragSearchPanel.style.top = `${Math.max(0, Math.round(rect.top))}px`;
      ragSearchPanel.style.left = `${Math.max(0, Math.round(rect.left))}px`;
      ragSearchPanel.style.width = `${Math.max(200, Math.round(rect.width))}px`;
      ragSearchPanel.style.height = `${Math.max(200, Math.round(rect.height))}px`;
      ragSearchPanel.style.right = "auto";
      ragSearchPanel.style.bottom = "auto";
      return;
    }

    let leftPx = 60;
    const sidebars = document.querySelectorAll("nav, aside");
    sidebars.forEach((sb) => {
      if (sb.id === "plaud-a2ui-panel" || sb.id === "plaud-queue-panel" || sb.id === "plaud-rag-search-panel") return;
      if (sb.closest("#plaud-a2ui-panel, #plaud-queue-panel, #plaud-rag-search-panel")) return;
      const cs = window.getComputedStyle(sb);
      if (cs.display === "none" || cs.visibility === "hidden") return;
      const r = sb.getBoundingClientRect();
      if (r.width > 0 && r.height >= 200 && r.left <= 120 && r.right <= Math.max(480, window.innerWidth * 0.6)) {
        leftPx = Math.max(leftPx, Math.round(r.right));
      }
    });
    const btn = document.querySelector('[data-plaud-rag-search-btn="true"]') || document.querySelector('[data-plaud-queue-btn="true"]');
    if (btn) {
      const rail = getLeftRailContainer(btn);
      const r = (rail || btn).getBoundingClientRect();
      if (r && r.right >= 40 && r.right <= 120) {
        leftPx = Math.max(leftPx, Math.round(r.right));
      }
    }
    ragSearchPanel.style.top = "0px";
    ragSearchPanel.style.left = `${leftPx}px`;
    ragSearchPanel.style.width = `${Math.max(200, window.innerWidth - leftPx)}px`;
    ragSearchPanel.style.height = `${window.innerHeight}px`;
    ragSearchPanel.style.right = "auto";
    ragSearchPanel.style.bottom = "auto";
  }

  function updateRagSearchRailButtonState() {
    const btn = document.querySelector('[data-plaud-rag-search-btn="true"]');
    if (!btn) return;
    btn.classList.toggle("active", isRagSearchOpen);
    btn.setAttribute("aria-pressed", isRagSearchOpen ? "true" : "false");
  }

  function createRagSearchRailButton() {
    const btn = document.createElement("button");
    btn.type = "button";
    btn.dataset.plaudRagSearchBtn = "true";
    btn.title = t("ragSearchRailTooltip");
    btn.setAttribute("aria-label", t("ragSearchRailTooltip"));
    btn.setAttribute("aria-pressed", "false");
    btn.innerHTML = SVG.search;
    btn.addEventListener("click", (e) => {
      e.preventDefault();
      e.stopPropagation();
      toggleRagSearchPanel();
    });
    return btn;
  }

  function ensureRagSearchSidebarButton(queueBtn) {
    const existing = document.querySelector('[data-plaud-rag-search-btn="true"]');
    if (existing) {
      updateRagSearchRailButtonState();
      return;
    }
    const anchor = queueBtn || document.querySelector('[data-plaud-queue-btn="true"]');
    if (!anchor) return;
    const btn = createRagSearchRailButton();
    anchor.insertAdjacentElement("afterend", btn);
    updateRagSearchRailButtonState();
  }

  function clearRagSearchColdTimer() {
    if (ragSearchColdTimer !== null) {
      clearTimeout(ragSearchColdTimer);
      ragSearchColdTimer = null;
    }
  }

  function closeRagSearchPanel() {
    if (!isRagSearchOpen) return;
    isRagSearchOpen = false;
    clearRagSearchColdTimer();
    ragSearchPanel.classList.remove("open");
    updateRagSearchRailButtonState();
  }

  function toggleRagSearchPanel() {
    isRagSearchOpen = !isRagSearchOpen;
    if (isRagSearchOpen) {
      if (isOpen) closePanel();
      try {
        window.dispatchEvent(new CustomEvent("plaud:close-a2ui-drawer"));
      } catch {}
      closeQueuePanel();
      updateRagSearchPanelOffset();
      ragSearchPanel.classList.add("open");
      resolveRagIdentity();
      renderRagSearchPanel();
      updateRagSearchRailButtonState();
      setTimeout(() => {
        const inp = ragSearchPanel.querySelector(".plaud-rag-search-input");
        if (inp && isRagSearchOpen) inp.focus();
      }, 0);
    } else {
      clearRagSearchColdTimer();
      ragSearchPanel.classList.remove("open");
      updateRagSearchRailButtonState();
    }
  }

  // Clicking any chat conversation link in LibreChat's sidebar closes full-pane overlays cleanly
  document.addEventListener("click", (e) => {
    if (!isRagSearchOpen && !isQueueOpen) return;
    const target = e.target;
    if (!target || typeof target.closest !== "function") return;
    if (
      target.closest("#plaud-rag-search-panel, #plaud-queue-panel, #plaud-a2ui-panel, #plaud-rag-ref-backdrop, #plaud-rsi-kamus-backdrop") ||
      target.closest('[data-plaud-rag-search-btn="true"], [data-plaud-queue-btn="true"]')
    ) {
      return;
    }
    if (target.closest('nav a, aside a, [data-testid="convo-item"], [data-testid="new-chat-button"]')) {
      closeRagSearchPanel();
      closeQueuePanel();
    }
  }, true);

  let ragSearchScope = "";
  let ragUserRole = "staff";
  let ragUserDept = "GLOBAL";
  let ragDeptFilter = "ALL";
  let ragUploadOpen = false;
  let ragUploadFile = null;
  let ragUploadDept = "GLOBAL";
  let ragUploadBusy = false;
  let ragUploadMsg = "";
  let ragUploadErr = false;

  const RAG_DEPARTMENTS = ["GLOBAL", "BA_SA", "QA", "PM", "DEV"];

  function buildRagAuthHeaders(includeJsonContentType = true) {
    const headers = includeJsonContentType ? { "Content-Type": "application/json" } : {};
    try {
      if (typeof window.__2enaiGetUserEmail === "function") {
        const em = String(window.__2enaiGetUserEmail() || "").trim();
        if (em) headers["X-2enAI-Email"] = em;
      }
      if (typeof window.__2enaiGetLibreChatRole === "function") {
        const lcr = String(window.__2enaiGetLibreChatRole() || "").trim();
        if (lcr) headers["X-2enAI-LibreChat-Role"] = lcr;
      }
      const jwtTok = String(window.__2enaiAuthToken || "").trim();
      if (jwtTok) headers["Authorization"] = `Bearer ${jwtTok}`;
    } catch {}
    return headers;
  }

  async function resolveRagIdentity() {
    try {
      const resp = await fetch(`${API_BASE}/api/v1/governance/me`, {
        headers: buildRagAuthHeaders(false),
      });
      if (!resp.ok) return;
      const me = await resp.json();
      ragUserRole = String(me?.role || "staff").toLowerCase();
      ragUserDept = String(me?.department_code || me?.department_id || "GLOBAL").toUpperCase();
      if (ragUserRole === "hod" && ragUserDept && ragUserDept !== "GLOBAL") {
        ragUploadDept = ragUserDept;
      }
      if (!ragSearchScope) {
        if (ragUserRole === "admin") {
          ragSearchScope = "ALL";
        } else if (ragUserDept && ragUserDept !== "GLOBAL") {
          ragSearchScope = `${ragUserDept} + GLOBAL`;
        } else {
          ragSearchScope = "GLOBAL";
        }
      }
      if (isRagSearchOpen) renderRagSearchPanel();
    } catch {}
  }

  function formatRagScopeLabel(rawScope) {
    const s = String(rawScope || "").trim().toUpperCase();
    if (!s || s === "ALL") {
      return ragUserRole === "admin" ? "ALL (Admin)" : "ALL";
    }
    return s.replace("+GLOBAL", " + GLOBAL");
  }

  async function executeRagFullSearch(queryText) {
    const q = String(queryText || "").trim();
    ragSearchQuery = q;
    if (!q) {
      ragSearchResults = [];
      ragSearchLoading = false;
      ragSearchColdStart = false;
      ragSearchAvailable = true;
      ragSearchHasSearched = false;
      clearRagSearchColdTimer();
      if (isRagSearchOpen) renderRagSearchPanel();
      return;
    }

    if (ragSearchAbortController) {
      try {
        ragSearchAbortController.abort();
      } catch {}
    }
    clearRagSearchColdTimer();
    const controller = new AbortController();
    ragSearchAbortController = controller;
    ragSearchLoading = true;
    ragSearchColdStart = false;
    ragSearchAvailable = true;
    if (isRagSearchOpen) renderRagSearchPanel();

    ragSearchColdTimer = setTimeout(() => {
      if (ragSearchAbortController === controller && ragSearchLoading) {
        ragSearchColdStart = true;
        if (isRagSearchOpen) renderRagSearchPanel();
      }
    }, 3000);

    try {
      const reqBody = {
        query: q,
        exclude_filename: "",
        top_k: 8,
      };
      if (ragUserRole === "admin" && ragDeptFilter && ragDeptFilter !== "ALL") {
        reqBody.department_filter = ragDeptFilter;
      }
      const resp = await fetch(`${API_BASE}/api/v1/canvas/rag-references`, {
        method: "POST",
        headers: buildRagAuthHeaders(true),
        body: JSON.stringify(reqBody),
        signal: controller.signal,
      });
      if (!resp.ok) {
        ragSearchAvailable = false;
        ragSearchResults = [];
      } else {
        const data = await resp.json();
        ragSearchAvailable = data?.available !== false;
        ragSearchScope = String(data?.scope_applied || data?.scope || "");
        ragSearchResults = Array.isArray(data?.sources)
          ? data.sources
          : (Array.isArray(data?.results) ? data.results : []);
      }
    } catch (err) {
      if (err && err.name === "AbortError") return;
      ragSearchAvailable = false;
      ragSearchResults = [];
    } finally {
      if (ragSearchAbortController === controller) {
        ragSearchAbortController = null;
        clearRagSearchColdTimer();
        ragSearchLoading = false;
        ragSearchColdStart = false;
        ragSearchHasSearched = true;
        if (isRagSearchOpen) renderRagSearchPanel();
      }
    }
  }

  function renderRagSearchPanel() {
    if (!isRagSearchOpen) {
      ragSearchPanel.classList.remove("open");
      return;
    }
    updateRagSearchPanelOffset();
    ragSearchPanel.classList.add("open");
    ragSearchPanel.setAttribute("aria-label", t("ragSearchTitle"));

    const prevScrollTop = ragSearchPanel.scrollTop;
    const prevInput = ragSearchPanel.querySelector(".plaud-rag-search-input");
    const wasInputFocused = prevInput && document.activeElement === prevInput;
    const prevSelStart = wasInputFocused ? prevInput.selectionStart : null;
    const prevSelEnd = wasInputFocused ? prevInput.selectionEnd : null;

    ragSearchPanel.textContent = "";

    const container = document.createElement("div");
    container.className = "plaud-q-container";

    // Header (matching AI Queue topbar)
    const topbar = document.createElement("div");
    topbar.className = "plaud-q-topbar";

    const titleGroup = document.createElement("div");
    const titleEl = document.createElement("h2");
    titleEl.className = "plaud-q-title";
    titleEl.textContent = t("ragSearchTitle");
    const subEl = document.createElement("div");
    subEl.className = "plaud-q-subtitle";
    subEl.textContent = t("ragSearchSubtitle");
    titleGroup.append(titleEl, subEl);
    const activeScope = ragSearchScope || "GLOBAL";
    const scopeBadge = document.createElement("span");
    scopeBadge.className = "plaud-rag-search-badge";
    scopeBadge.style.display = "inline-block";
    scopeBadge.style.marginTop = "6px";
    scopeBadge.textContent = `Scope: ${formatRagScopeLabel(activeScope)}`;
    titleGroup.appendChild(scopeBadge);

    const actions = document.createElement("div");
    actions.className = "plaud-q-actions";

    const backBtn = document.createElement("button");
    backBtn.type = "button";
    backBtn.className = "plaud-q-btn plaud-q-btn-primary";
    backBtn.title = t("backToChatTitle");
    setButtonIconLabel(backBtn, SVG.arrowLeft, t("backBtn"));
    backBtn.addEventListener("click", () => {
      closeRagSearchPanel();
    });

    actions.append(createLangToggle(), backBtn);
    topbar.append(titleGroup, actions);
    container.appendChild(topbar);

    // Prominent Search Bar
    const searchForm = document.createElement("form");
    searchForm.className = "plaud-rag-search-form";
    searchForm.addEventListener("submit", (ev) => {
      ev.preventDefault();
      executeRagFullSearch(searchInput.value);
    });

    const searchInput = document.createElement("input");
    searchInput.type = "text";
    searchInput.className = "plaud-rag-search-input";
    searchInput.value = ragSearchQuery;
    searchInput.placeholder = t("ragSearchPlaceholder");
    searchInput.setAttribute("aria-label", t("ragRefQueryAria"));
    searchInput.addEventListener("input", (ev) => {
      ragSearchQuery = ev.target.value;
    });

    const searchBtn = document.createElement("button");
    searchBtn.type = "submit";
    searchBtn.className = "plaud-q-btn plaud-q-btn-primary";
    searchBtn.style.height = "42px";
    searchBtn.style.padding = "0 18px";
    searchBtn.disabled = ragSearchLoading;
    setButtonIconLabel(searchBtn, SVG.search, t("ragRefSearchBtn"));

    searchForm.append(searchInput);
    if (ragUserRole === "admin") {
      const deptSel = document.createElement("select");
      deptSel.dataset.plaudRagDeptFilter = "true";
      deptSel.style.cssText =
        "height:42px;border-radius:10px;padding:0 10px;font-size:12.5px;border:1px solid var(--plaud-border,#404040);background:var(--plaud-surface,#212121);color:var(--plaud-text,#f3f4f6);cursor:pointer;";
      const allOpt = document.createElement("option");
      allOpt.value = "ALL";
      allOpt.textContent = currentLang === "en" ? "All Departments" : "Semua Jabatan";
      if (ragDeptFilter === "ALL") allOpt.selected = true;
      deptSel.appendChild(allOpt);
      RAG_DEPARTMENTS.forEach((dc) => {
        const opt = document.createElement("option");
        opt.value = dc;
        opt.textContent = dc;
        if (ragDeptFilter === dc) opt.selected = true;
        deptSel.appendChild(opt);
      });
      deptSel.addEventListener("change", () => {
        ragDeptFilter = deptSel.value;
        if (ragSearchQuery.trim()) executeRagFullSearch(ragSearchQuery);
      });
      searchForm.appendChild(deptSel);
    }
    searchForm.appendChild(searchBtn);
    container.appendChild(searchForm);

    // Collapsible "Upload to Department Archive" panel (Admin & HOD only)
    if (ragUserRole === "admin" || ragUserRole === "hod") {
      const isEn = currentLang === "en";
      const upBox = document.createElement("div");
      upBox.style.cssText =
        "margin-top:10px;margin-bottom:12px;padding:10px 14px;border-radius:10px;border:1px solid var(--plaud-border,#333333);background:var(--plaud-surface-2,rgba(128,128,128,0.08));";

      const upToggle = document.createElement("button");
      upToggle.type = "button";
      upToggle.dataset.plaudRagUploadToggle = "true";
      upToggle.style.cssText =
        "border:none;background:transparent;color:inherit;font-size:12.5px;font-weight:600;cursor:pointer;padding:2px 0;display:inline-flex;align-items:center;gap:6px;";
      upToggle.textContent =
        (ragUploadOpen ? "▼ " : "▶ ") +
        (isEn ? "Upload to Department Archive (.pdf, .docx, .txt, .md)" : "Muat Naik ke Arkib Jabatan (.pdf, .docx, .txt, .md)");
      upToggle.addEventListener("click", () => {
        ragUploadOpen = !ragUploadOpen;
        renderRagSearchPanel();
      });
      upBox.appendChild(upToggle);

      if (ragUploadOpen) {
        const row = document.createElement("div");
        row.style.cssText =
          "display:flex;align-items:center;gap:8px;flex-wrap:wrap;margin-top:10px;";

        const isHod = ragUserRole === "hod";
        const effDept = isHod ? (ragUserDept || "GLOBAL") : (ragUploadDept || "GLOBAL");
        if (isHod) ragUploadDept = effDept;

        const targetDeptSel = document.createElement("select");
        targetDeptSel.disabled = isHod;
        targetDeptSel.style.cssText =
          "height:36px;border-radius:8px;padding:0 10px;font-size:12.5px;border:1px solid var(--plaud-border,#404040);background:var(--plaud-surface,#212121);color:var(--plaud-text,#f3f4f6);";
        RAG_DEPARTMENTS.forEach((dc) => {
          const opt = document.createElement("option");
          opt.value = dc;
          opt.textContent = dc;
          if (effDept === dc) opt.selected = true;
          targetDeptSel.appendChild(opt);
        });
        targetDeptSel.addEventListener("change", () => {
          ragUploadDept = targetDeptSel.value;
        });

        const fileInp = document.createElement("input");
        fileInp.type = "file";
        fileInp.accept = ".pdf,.docx,.txt,.md";
        fileInp.style.cssText = "font-size:12px;flex:1 1 200px;";
        fileInp.addEventListener("change", () => {
          ragUploadFile = fileInp.files && fileInp.files[0] ? fileInp.files[0] : null;
          ragUploadMsg = "";
          ragUploadErr = false;
          renderRagSearchPanel();
        });

        const idxBtn = document.createElement("button");
        idxBtn.type = "button";
        idxBtn.className = "plaud-q-btn plaud-q-btn-primary";
        idxBtn.style.height = "36px";
        idxBtn.disabled = ragUploadBusy || !ragUploadFile;
        idxBtn.textContent = ragUploadBusy
          ? (isEn ? "Indexing..." : "Mengindeks...")
          : (isEn ? "Index Document" : "Indeks Dokumen");
        idxBtn.addEventListener("click", async () => {
          if (!ragUploadFile) return;
          ragUploadBusy = true;
          ragUploadMsg = "";
          ragUploadErr = false;
          renderRagSearchPanel();
          try {
            const fd = new FormData();
            fd.append("file", ragUploadFile);
            fd.append("department_id", effDept);
            fd.append("doc_type", "reference");
            const resp = await fetch(`${API_BASE}/api/v1/canvas/rag-ingest`, {
              method: "POST",
              headers: buildRagAuthHeaders(false),
              body: fd,
            });
            const data = await resp.json().catch(() => ({}));
            if (!resp.ok) {
              throw new Error(data.detail || `HTTP ${resp.status}`);
            }
            ragUploadMsg = isEn
              ? `Indexed "${data.filename}" (${data.chunks_indexed} chunks) -> ${data.department_id}`
              : `Diindeks "${data.filename}" (${data.chunks_indexed} bahagian) -> ${data.department_id}`;
            ragUploadFile = null;
            if (ragSearchQuery.trim()) {
              executeRagFullSearch(ragSearchQuery);
            }
          } catch (err) {
            ragUploadErr = true;
            ragUploadMsg = String(err?.message || err || "Upload failed");
          } finally {
            ragUploadBusy = false;
            renderRagSearchPanel();
          }
        });

        row.append(targetDeptSel, fileInp, idxBtn);
        upBox.appendChild(row);

        if (ragUploadMsg) {
          const msgEl = document.createElement("div");
          msgEl.style.cssText =
            "margin-top:8px;font-size:12px;font-weight:500;color:" +
            (ragUploadErr ? "#f87171" : "#10b981") +
            ";";
          msgEl.textContent = ragUploadMsg;
          upBox.appendChild(msgEl);
        }
      }
      container.appendChild(upBox);
    }

    // Results / States Area
    if (ragSearchLoading) {
      const box = document.createElement("div");
      box.className = ragSearchColdStart ? "plaud-rag-search-state cold" : "plaud-rag-search-state";
      box.textContent = ragSearchColdStart ? t("ragSearchColdStart") : t("ragRefSearching");
      container.appendChild(box);
    } else if (!ragSearchAvailable) {
      const box = document.createElement("div");
      box.className = "plaud-rag-search-state offline";
      box.textContent = t("ragRefOffline");
      container.appendChild(box);
    } else if (!ragSearchHasSearched) {
      const box = document.createElement("div");
      box.className = "plaud-rag-search-state";
      box.textContent = t("ragSearchInitialHint");
      container.appendChild(box);
    } else if (ragSearchResults.length === 0) {
      const box = document.createElement("div");
      box.className = "plaud-rag-search-state";
      box.textContent = t("ragRefEmpty");
      container.appendChild(box);
    } else {
      const meta = document.createElement("div");
      meta.className = "plaud-rag-search-meta";
      meta.textContent = t("ragSearchResultsCount", { count: ragSearchResults.length });
      container.appendChild(meta);

      const listEl = document.createElement("div");
      listEl.className = "plaud-rag-search-results";

      ragSearchResults.forEach((item) => {
        const card = document.createElement("div");
        card.className = "plaud-rag-search-card";

        const head = document.createElement("div");
        head.className = "plaud-rag-search-card-head";

        const fnEl = document.createElement("div");
        fnEl.className = "plaud-rag-search-filename";
        fnEl.textContent = String(item?.filename || "Minit_Mesyuarat.pdf");

        const pct = Math.max(0, Math.min(100, Math.round(Number(item?.score || 0) * 100)));
        const badgeGroup = document.createElement("div");
        badgeGroup.style.display = "flex";
        badgeGroup.style.alignItems = "center";
        badgeGroup.style.gap = "6px";

        const rawDept = String(item?.department_id || "GLOBAL").trim().toUpperCase();
        const deptBadge = document.createElement("span");
        deptBadge.className = "plaud-rag-search-badge";
        deptBadge.textContent = rawDept === "GLOBAL" ? "Global" : rawDept;
        badgeGroup.appendChild(deptBadge);

        const badge = document.createElement("span");
        badge.className = "plaud-rag-search-badge";
        badge.title = `${t("ragRefMatchLabel")}: ${pct}%`;
        badge.textContent = `${pct}%`;
        badgeGroup.appendChild(badge);

        head.append(fnEl, badgeGroup);

        const snippetEl = document.createElement("p");
        snippetEl.className = "plaud-rag-search-snippet";
        const rawSnippet = String(item?.snippet || "").trim().replace(/\s+/g, " ");
        let displaySnippet = rawSnippet;
        if (displaySnippet && !/[.!?…"”]$/.test(displaySnippet)) {
          const lastSpace = displaySnippet.lastIndexOf(" ");
          if (lastSpace > 24) {
            displaySnippet = displaySnippet.slice(0, lastSpace).replace(/[,;:\-–—]+$/, "");
          }
          displaySnippet += "…";
        }
        snippetEl.textContent = displaySnippet;

        card.append(head, snippetEl);

        const rawRefFilename = String(item?.filename || "").trim().split(/[\\/]/).pop() || "";
        const directPdfUrl = rawRefFilename.toLowerCase().endsWith(".pdf")
          ? `${API_BASE}/api/v1/canvas/rag-pdf/${encodeURIComponent(rawRefFilename)}`
          : sanitizeHttpUrl(item?.pdf_url);
        const ncUrl = sanitizeHttpUrl(item?.nextcloud_url);
        if (directPdfUrl || ncUrl) {
          const foot = document.createElement("div");
          foot.className = "plaud-rag-search-card-foot";
          foot.style.display = "flex";
          foot.style.gap = "8px";
          if (directPdfUrl) {
            const openLink = document.createElement("a");
            openLink.className = "plaud-q-btn";
            openLink.href = directPdfUrl;
            openLink.target = "_blank";
            openLink.rel = "noopener noreferrer";
            setButtonIconLabel(openLink, SVG.externalLink, t("ragRefOpenPdf"));
            foot.appendChild(openLink);
          }
          if (ncUrl) {
            const ncLink = document.createElement("a");
            ncLink.className = "plaud-q-btn";
            ncLink.href = ncUrl;
            ncLink.target = "_blank";
            ncLink.rel = "noopener noreferrer";
            setButtonIconLabel(ncLink, SVG.externalLink, "Nextcloud");
            foot.appendChild(ncLink);
          }
          card.appendChild(foot);
        }

        listEl.appendChild(card);
      });

      container.appendChild(listEl);
    }

    ragSearchPanel.appendChild(container);
    ragSearchPanel.scrollTop = prevScrollTop;
    if (wasInputFocused) {
      searchInput.focus();
      if (prevSelStart !== null && prevSelEnd !== null) {
        try {
          searchInput.setSelectionRange(prevSelStart, prevSelEnd);
        } catch {}
      }
    }
  }

  window.addEventListener("plaud:templates-updated", function () {
    loadDocumentTemplates(true).then(function () {
      if (typeof renderPdfTemplateBar === "function") {
        try {
          renderPdfTemplateBar();
        } catch (_err) {}
      }
    });
  });

  // Load Admin & HOD Governance Hub + Agent 3 Template Picker with cache-busting params
  (function loadGovernanceAndPickerScripts() {
    try {
      if (!window.__plaudGovHubLoaded && !document.getElementById("plaud-gov-hub-script")) {
        const script = document.createElement("script");
        script.id = "plaud-gov-hub-script";
        script.src = `${API_BASE}/static/governance-hub.js?v=20261223b`;
        script.async = true;
        (document.head || document.documentElement).appendChild(script);
      }
      if (!window.__plaudTemplatePickerLoaded && !document.getElementById("plaud-template-picker-script")) {
        const tpScript = document.createElement("script");
        tpScript.id = "plaud-template-picker-script";
        tpScript.src = `${API_BASE}/static/template-picker.js?v=20261218a`;
        tpScript.async = true;
        (document.head || document.documentElement).appendChild(tpScript);
      }
    } catch (_err) {}
  })();

  window.openPlaudA2UICanvas = openCanvas;
})();
