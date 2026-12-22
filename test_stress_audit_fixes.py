"""
Targeted verification suite for Agent 2 (ai-service/) systemic anti-hallucination,
5W1H grounding, punctuation, dialogue cleanup, and DBP/SV formatting fixes.
All test cases are 100% synthetic and topic-agnostic.
"""

import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "ai-service"))

from dialogue_pronouns import clean_spoken_dialogue_for_minutes
from grounding import (
    filter_superseded_pic_actions,
    ground_minutes_output,
    index_transcript_lines,
    sanitize_ungrounded_weekdays,
)
from main import normalize_sv_minutes_pipeline
from minutes_core import (
    clean_common_bm_typos,
    normalize_meeting_title_string,
    sanitize_meeting_title,
    split_sentences,
)


class TestStressAuditFixes(unittest.TestCase):
    # --- P0.1: Time/decimal dots & comma-splice closing guard ---
    def test_split_sentences_protects_time_and_decimal_dots(self):
        text = (
            "Sesi ujian bermula jam 8.00 malam dan tamat jam 10.00 pagi esok. "
            "Kos seunit ialah RM 0.50 dengan kadar ketepatan 99.9 peratus. "
            "Semua pihak mengesahkan perkara tersebut."
        )
        sents = split_sentences(text)
        self.assertEqual(len(sents), 3)
        self.assertIn("jam 8.00 malam", sents[0])
        self.assertIn("jam 10.00 pagi", sents[0])
        self.assertIn("RM 0.50", sents[1])
        self.assertIn("99.9 peratus", sents[1])
        self.assertIn("Semua pihak", sents[2])

    def test_comma_splice_closing_guard_and_adjournment_time(self):
        transcript = (
            "Puan Hani: Selamat pagi semua. Hari ini 10 Januari 2026 kita semak pelan logistik.\n"
            "Encik Rafi: Semakan inventori gudang berjalan lancar tanpa kelewatan.\n"
            "Puan Hani: Baik, kita jumpa lagi sesi raptai pada 15 Januari, mesyuarat ditangguhkan pukul 12.02 tengah hari."
        )
        raw_json = {
            "title": "MESYUARAT PELAN LOGISTIK",
            "metadata": {"tarikh_masa": "10 Januari 2026"},
            "perkara_dibincangkan": [
                {
                    "tajuk": "Semakan Inventori",
                    "subpoints": [
                        "Semakan inventori gudang berjalan lancar tanpa kelewatan.",
                        "Mesyuarat ditangguhkan pukul 12.02 tengah hari.",
                    ],
                }
            ],
            "keputusan_mesyuarat": [
                "Mesyuarat ditangguhkan pada 12.02 tengah hari.",
            ],
            "tindakan_susulan": [],
            "penutup": "Kita jumpa lagi sesi raptai pada 15 Januari, mesyuarat ditangguhkan pukul 12.02 tengah hari.",
        }
        res = normalize_sv_minutes_pipeline(raw_json, transcript)
        # Rehearsal date (15 Januari) must NOT bleed into Section 5; pukul -> jam
        self.assertNotIn("15 Januari", res.penutup)
        self.assertIn("12.02 tengah hari", res.penutup)
        self.assertIn("jam 12.02", res.penutup.lower())
        self.assertNotIn("pukul", res.penutup.lower())
        # Adjournment line must NOT leak into Section 2 or Section 3
        for tp in res.perkara_dibincangkan:
            for sp in tp.subpoints:
                self.assertNotIn("ditangguhkan", sp.lower())
        for dec in res.keputusan_mesyuarat:
            self.assertNotIn("ditangguhkan", dec.lower())

    # --- P0.2: Expanded completed / past-work rejection & zero-action meeting ---
    def test_expanded_past_work_rejection_filter(self):
        transcript = (
            "Encik Faris: Selamat pagi semua. Mesyuarat diadakan pada 20 Disember 2026. Tiada tugasan baharu akan diagihkan hari ini.\n"
            "Puan Laila: Audit keselamatan telah pun selesai dijalankan oleh pasukan pada 10 Disember.\n"
            "Encik Danial: Ralat konfigurasi telah diperbetulkan sepenuhnya pada 30 November.\n"
            "Puan Nisa: Borang cukai telah pun selesai disediakan dan difailkan pada bulan November lalu.\n"
            "Encik Hakim: Laporan ringkas sudah saya muat naik ke portal pagi tadi.\n"
            "Encik Faris: Terima kasih semua, mesyuarat ditangguhkan jam 11.00 pagi."
        )
        _, indexed = index_transcript_lines(transcript)
        parsed = {
            "tindakan_susulan": [
                {
                    "what": "Menjalankan audit keselamatan sistem",
                    "who": "Puan Laila",
                    "when": "10 Disember",
                    "line_id": "L002",
                    "quote": "telah pun selesai dijalankan oleh pasukan pada 10 Disember",
                },
                {
                    "what": "Memperbetulkan ralat konfigurasi",
                    "who": "Encik Danial",
                    "when": "30 November",
                    "line_id": "L003",
                    "quote": "telah diperbetulkan sepenuhnya pada 30 November",
                },
                {
                    "what": "Memfailkan borang cukai syarikat",
                    "who": "Puan Nisa",
                    "when": "November",
                    "line_id": "L004",
                    "quote": "telah pun selesai disediakan dan difailkan pada bulan November lalu",
                },
                {
                    "what": "Memuat naik laporan ringkas ke portal",
                    "who": "Encik Hakim",
                    "when": "Pagi tadi",
                    "line_id": "L005",
                    "quote": "sudah saya muat naik ke portal pagi tadi",
                },
            ]
        }
        stats = {}
        grounded = ground_minutes_output(parsed, indexed, stats_out=stats)
        self.assertEqual(grounded["tindakan_susulan"], [])
        self.assertEqual(stats["rejected_past_work"], 4)

    # --- P0.3: No false budget-pending suffix & Section 3 extraction ---
    def test_no_false_budget_pending_suffix_and_preserves_approving_body(self):
        transcript = (
            "Puan Suraya: Selamat pagi. Kita bincang dua usul perolehan hari ini.\n"
            "Puan Suraya: Pertama, keputusan rasmi kita luluskan naik taraf pelayan sandaran dengan segera.\n"
            "Encik Azlan: Kedua, cadangan pembelian lesen analitik baharu masih menunggu kelulusan CFO sebelum boleh dilaksanakan.\n"
            "Puan Suraya: Pembekal luar juga bersetuju memberi diskaun penyelenggaraan.\n"
            "Puan Suraya: Mesyuarat ditangguhkan jam 3.00 petang."
        )
        raw_json = {
            "title": "MESYUARAT PEROLEHAN IT",
            "perkara_dibincangkan": [
                {
                    "tajuk": "Perolehan Pelayan dan Lesen",
                    "subpoints": ["Usul naik taraf pelayan sandaran dan pembelian lesen analitik dibincangkan."],
                }
            ],
            "keputusan_mesyuarat": [
                "Kelulusan naik taraf pelayan sandaran dengan segera.",
                "Kelulusan pembelian lesen analitik baharu.",
                "Diluluskan oleh pihak pengurusan.",
                "Telah diluluskan dan disahkan.",
            ],
            "tindakan_susulan": [],
            "penutup": "Mesyuarat ditangguhkan jam 3.00 petang.",
        }
        res = normalize_sv_minutes_pipeline(raw_json, transcript)
        dec_joined = " | ".join(res.keputusan_mesyuarat)
        # Approved server upgrade must NOT get '(tertakluk kepada kelulusan bajet)'
        for d in res.keputusan_mesyuarat:
            if "pelayan sandaran" in d.lower():
                self.assertNotIn("tertakluk kepada kelulusan bajet", d.lower())
        # Pending analytics license must preserve CFO, never hardcoded 'bajet'
        self.assertIn("CFO", dec_joined)
        self.assertNotIn("tertakluk kepada kelulusan bajet", dec_joined.lower())
        # Truncated fragments must be rejected
        self.assertFalse(any(d.lower().startswith("diluluskan oleh") for d in res.keputusan_mesyuarat))
        self.assertFalse(any(d.lower().startswith("telah diluluskan dan") for d in res.keputusan_mesyuarat))

    def test_explicit_resolution_extraction_avoids_tanpa_ketetapan_fallback(self):
        transcript = (
            "Encik Kamal: Selamat pagi. Hari ini kita muktamadkan jadual penyelenggaraan tahunan.\n"
            "Encik Kamal: Keputusan rasmi kita muktamadkan jadual penyelenggaraan pada setiap Sabtu minggu pertama.\n"
            "Puan Maya: Mesyuarat bersetuju meluluskan peluasan waktu operasi kaunter hingga jam 8.00 malam.\n"
            "Encik Kamal: Mesyuarat ditangguhkan jam 10.30 pagi."
        )
        raw_json = {
            "title": "MESYUARAT PENYELENGGARAAN",
            "perkara_dibincangkan": [
                {
                    "tajuk": "Jadual Penyelenggaraan",
                    "subpoints": ["Jadual penyelenggaraan dan waktu operasi kaunter dibincangkan."],
                }
            ],
            "keputusan_mesyuarat": [],
            "tindakan_susulan": [],
            "penutup": "Mesyuarat ditangguhkan jam 10.30 pagi.",
        }
        res = normalize_sv_minutes_pipeline(raw_json, transcript)
        self.assertTrue(len(res.keputusan_mesyuarat) >= 1)
        self.assertFalse(any("tanpa ketetapan baharu" in d.lower() for d in res.keputusan_mesyuarat))

    # --- P0.4: Floor handoffs, min-4-words, undecided PIC, delegation, passive, dedup, weekday/date ---
    def test_floor_handoff_filtered_in_grounding(self):
        transcript = (
            "Puan Aina: Encik Razak, sila bentangkan slaid kewangan sekarang.\n"
            "Encik Razak: Baik, saya kongsikan paparan prestasi di skrin sekarang.\n"
            "Encik Razak: Saya akan menghantar laporan akhir sebelum 28 Disember 2026."
        )
        _, indexed = index_transcript_lines(transcript)
        parsed = {
            "tindakan_susulan": [
                {
                    "what": "Membentangkan slaid kewangan sekarang",
                    "who": "Encik Razak",
                    "when": "Tidak dinyatakan",
                    "line_id": "L001",
                    "quote": "sila bentangkan slaid kewangan sekarang",
                },
                {
                    "what": "Mengongsikan paparan prestasi di skrin",
                    "who": "Encik Razak",
                    "when": "Tidak dinyatakan",
                    "line_id": "L002",
                    "quote": "kongsikan paparan prestasi di skrin sekarang",
                },
                {
                    "what": "Menghantar laporan akhir kepada pihak pengurusan",
                    "who": "Encik Razak",
                    "when": "28 Disember 2026",
                    "line_id": "L003",
                    "quote": "Saya akan menghantar laporan akhir sebelum 28 Disember 2026",
                },
            ]
        }
        grounded = ground_minutes_output(parsed, indexed)
        self.assertEqual(len(grounded["tindakan_susulan"]), 1)
        self.assertIn("laporan akhir", grounded["tindakan_susulan"][0]["tindakan"].lower())

    def test_min_4_words_enforced_after_cleanup_and_undecided_pic(self):
        transcript = (
            "Puan Nora: Selamat pagi. Mesyuarat diadakan pada 20 Disember 2026.\n"
            "Puan Nora: Kita perlu menyusun jadual latihan pengguna baharu tetapi belum putuskan lagi siapa yang akan mengendalikannya.\n"
            "Encik Zaki: Baik, perkara itu dicatat."
        )
        raw_json = {
            "title": "MESYUARAT LATIHAN PENGGUNA",
            "perkara_dibincangkan": [
                {"tajuk": "Latihan Pengguna", "subpoints": ["Jadual latihan pengguna baharu perlu disusun."]}
            ],
            "keputusan_mesyuarat": [],
            "tindakan_susulan": [
                # After ungrounded date stripping ('pada 29 Disember 2026' is ungrounded), 'Pengesahan' has 1 word -> MUST be dropped
                {"tindakan": "Pengesahan pada 29 Disember 2026", "pihak_berkaitan": "Encik Zaki", "sasaran_status": "Tidak dinyatakan"},
                # Undecided PIC -> MUST be forced to 'Tidak dinyatakan' so Semakan 5W1H triggers
                {"tindakan": "Menyusun jadual latihan pengguna baharu", "pihak_berkaitan": "Puan Nora", "sasaran_status": "Tidak dinyatakan"},
            ],
            "penutup": "Mesyuarat ditangguhkan.",
        }
        res = normalize_sv_minutes_pipeline(raw_json, transcript)
        self.assertEqual(len(res.tindakan_susulan), 1)
        self.assertEqual(res.tindakan_susulan[0].pihak_berkaitan, "Tidak dinyatakan")
        self.assertIn("Semakan 5W1H", res.pengesahan_sebelum_edaran)

    def test_superseded_pic_and_delegation_accuracy(self):
        transcript = (
            "Encik Arman: Saya serahkan tugas PIC audit kepada Puan Salma.\n"
            "Puan Salma: Baik, saya akan melengkapkan laporan audit sebelum Jumaat."
        )
        actions = [
            {"tindakan": "Melengkapkan laporan audit keselamatan", "pihak_berkaitan": "Encik Arman", "sasaran_status": "Hari Jumaat"},
            {"tindakan": "Melengkapkan laporan audit keselamatan", "pihak_berkaitan": "Puan Salma", "sasaran_status": "Hari Jumaat"},
        ]
        filtered = filter_superseded_pic_actions(actions, transcript)
        self.assertEqual(len(filtered), 1)
        self.assertEqual(filtered[0]["pihak_berkaitan"], "Puan Salma")

        # Single-row handover via 'tukar PIC kepada'
        t2 = "Encik Arman: Kita tukar PIC kepada Puan Salma untuk semakan vendor."
        a2 = [{"tindakan": "Menjalankan semakan pematuhan vendor", "pihak_berkaitan": "Encik Arman", "sasaran_status": "Hari Jumaat"}]
        f2 = filter_superseded_pic_actions(a2, t2)
        self.assertEqual(len(f2), 1)
        self.assertEqual(f2[0]["pihak_berkaitan"], "Puan Salma")

    def test_sec4_weekday_sanitization_and_target_date_isolation(self):
        # 25 Disember 2026 is Friday (Jumaat), NOT Khamis -> must strip 'Hari Khamis & '
        cleaned_wd = sanitize_ungrounded_weekdays(
            "Hari Khamis & 25 Disember 2026",
            "Kita sasarkan siap pada hari Khamis atau 25 Disember 2026.",
        )
        self.assertEqual(cleaned_wd, "25 Disember 2026")

        # Past incident date (19 Disember) must NOT concatenate with future deadline (24 Disember 2026)
        transcript = (
            "Puan Dina: Selamat pagi. Hari ini 21 Disember 2026 kita semak laporan gangguan.\n"
            "Encik Fikri: Saya akan menyediakan laporan pasca-mortem bagi insiden pada 19 Disember sebelum 24 Disember 2026.\n"
            "Puan Dina: Terima kasih, mesyuarat ditangguhkan jam 11.15 pagi."
        )
        raw_json = {
            "title": "MESYUARAT SEMAKAN GANGGUAN",
            "perkara_dibincangkan": [
                {"tajuk": "Laporan Gangguan", "subpoints": ["Insiden gangguan berlaku pada 19 Disember."]}
            ],
            "keputusan_mesyuarat": [],
            "tindakan_susulan": [
                {
                    "tindakan": "Menyediakan laporan pasca-mortem gangguan sistem",
                    "pihak_berkaitan": "Encik Fikri",
                    "sasaran_status": "19 Disember & 24 Disember 2026",
                }
            ],
            "penutup": "Mesyuarat ditangguhkan jam 11.15 pagi.",
        }
        res = normalize_sv_minutes_pipeline(raw_json, transcript)
        self.assertEqual(len(res.tindakan_susulan), 1)
        self.assertEqual(res.tindakan_susulan[0].sasaran_status, "24 Disember 2026")

    def test_proposal_execution_dedup_and_passive_commitment(self):
        transcript = (
            "Puan Hana: Selamat pagi semua. Kita semak pelan edaran manual.\n"
            "Encik Farid: Manual operasi baharu akan dikongsikan kepada semua cawangan sebelum 30 Disember 2026.\n"
            "Puan Hana: Mesyuarat ditangguhkan jam 4.00 petang."
        )
        raw_json = {
            "title": "MESYUARAT EDARAN MANUAL",
            "perkara_dibincangkan": [
                {"tajuk": "Edaran Manual Operasi", "subpoints": ["Manual operasi baharu telah disemak."]}
            ],
            "keputusan_mesyuarat": [],
            "tindakan_susulan": [
                {
                    "tindakan": "Mencadangkan supaya manual operasi baharu dikongsikan kepada cawangan",
                    "pihak_berkaitan": "Tidak dinyatakan",
                    "sasaran_status": "Tidak dinyatakan",
                },
                {
                    "tindakan": "Mengongsikan manual operasi baharu kepada semua cawangan",
                    "pihak_berkaitan": "Encik Farid",
                    "sasaran_status": "30 Disember 2026",
                },
            ],
            "penutup": "Mesyuarat ditangguhkan jam 4.00 petang.",
        }
        res = normalize_sv_minutes_pipeline(raw_json, transcript)
        self.assertEqual(len(res.tindakan_susulan), 1)
        self.assertEqual(res.tindakan_susulan[0].pihak_berkaitan, "Encik Farid")
        self.assertEqual(res.tindakan_susulan[0].sasaran_status, "30 Disember 2026")

    # --- P1.5 & P1.6: Dialogue cleanup, personal 'saya', Sec 1.1, titles, Topik N, incomplete bullets ---
    def test_dialogue_interjections_and_vocative_cleanup(self):
        self.assertEqual(
            clean_spoken_dialogue_for_minutes("Waalaikumussalam, sekejap ya, laporan sudah siap, ya Ahmad."),
            "Laporan sudah siap.",
        )
        self.assertEqual(
            clean_spoken_dialogue_for_minutes("Oh kalau macam tu, buat mesyuarat kat bilik utama."),
            "Mengadakan mesyuarat di bilik utama.",
        )
        self.assertEqual(
            clean_spoken_dialogue_for_minutes("Tu, ya betul, soalan yang baik. Data telah disahkan."),
            "Data telah disahkan.",
        )

    def test_personal_leave_saya_and_sec1_casual_and_sec4_pronouns(self):
        transcript = (
            "Puan Zura: Selamat petang semua, terima kasih sebab buat mesyuarat kat bilik latihan awal pagi ini, jam 2.00 petang.\n"
            "Encik Syafiq: Saya akan bercuti tahunan pada minggu hadapan selama tiga hari.\n"
            "Puan Zura: Tiada daripada saya.\n"
            "Encik Syafiq: Hantar laporan prestasi kepada saya supaya kita sempat semak sebelum Jumaat.\n"
            "Puan Zura: Mesyuarat ditangguhkan pukul 3.30 petang."
        )
        raw_json = {
            "title": "EKSTRAK FAKTA MESYUARAT: SEMAKAN PRESTASI SUKU TAHUN",
            "perkara_dibincangkan": [
                {
                    "tajuk": "Topik 1",
                    "subpoints": [
                        "Saya akan bercuti tahunan pada minggu hadapan selama tiga hari.",
                        "Tiada daripada saya.",
                        "Penyelarasan jadual perlu dilakukan supaya semua.",
                    ],
                },
                {
                    "tajuk": "Adakah Terdapat Sebarang Kerentanan Kritikal Yang Ditemui?",
                    "subpoints": [
                        "Imbasan keselamatan merekodkan sifar kerentanan kritikal pada zon $UTC+8$",
                    ],
                },
            ],
            "keputusan_mesyuarat": [],
            "tindakan_susulan": [
                {
                    "tindakan": "Hantar laporan prestasi kepada saya supaya kita sempat semak",
                    "pihak_berkaitan": "Encik Syafiq",
                    "sasaran_status": "Hari Jumaat",
                }
            ],
            "penutup": "Mesyuarat ditangguhkan pukul 3.30 petang.",
        }
        res = normalize_sv_minutes_pipeline(raw_json, transcript)
        # Title prefix stripped
        self.assertNotIn("EKSTRAK FAKTA", res.title)
        self.assertIn("SEMAKAN PRESTASI", res.title)
        # Section 1.1: buat->mengadakan, kat->di, contradictory 'awal pagi ini,' stripped
        sec1 = " ".join(res.ucapan_pengerusi)
        self.assertNotIn("awal pagi ini", sec1.lower())
        self.assertNotIn(" kat ", sec1.lower())
        self.assertIn("mengadakan mesyuarat", sec1.lower())
        # Section 2: no generic 'Topik 1' or question heading; no 'pasukan akan bercuti'; no '$UTC+8$'; trailing period enforced
        for tp in res.perkara_dibincangkan:
            self.assertNotRegex(tp.tajuk.lower(), r"^topik\s+\d+$")
            self.assertNotIn("adakah", tp.tajuk.lower())
            self.assertFalse(tp.tajuk.endswith("?"))
            for sp in tp.subpoints:
                self.assertNotIn("pasukan akan bercuti", sp.lower())
                self.assertNotIn("tiada daripada", sp.lower())
                self.assertNotIn("$UTC+8$", sp)
                self.assertFalse(sp.lower().endswith("supaya semua."))
                self.assertTrue(sp.endswith("."))
        # Section 4: no raw 'saya' or 'kita'
        for a in res.tindakan_susulan:
            self.assertNotRegex(a.tindakan.lower(), r"\b(?:saya|kita|kamu)\b")
        # Section 5: pukul -> jam
        self.assertIn("jam 3.30 petang", res.penutup.lower())
        self.assertNotIn("pukul", res.penutup.lower())

    # --- P1.6 Title prefix strip & P2.7 DBP/Typo mappings ---
    def test_title_prefix_strip_and_dbp_typo_mappings(self):
        self.assertEqual(sanitize_meeting_title("EKSTRAK FAKTA MESYUARAT: SEMAKAN OPERASI"), "SEMAKAN OPERASI")
        self.assertEqual(sanitize_meeting_title("EKSTRAK MESYUARAT: AUDIT DALAMAN"), "AUDIT DALAMAN")
        self.assertEqual(sanitize_meeting_title("SESI MESYUARAT: PERANCANGAN STRATEGIK"), "PERANCANGAN STRATEGIK")
        self.assertEqual(sanitize_meeting_title("MINIT MESYUARAT: PENGURUSAN RISIKO"), "PENGURUSAN RISIKO")
        self.assertEqual(
            normalize_meeting_title_string("EKSTRAK FAKTA MESYUARAT: SEMAKAN OPERASI"),
            "SEMAKAN OPERASI",
        )

        self.assertEqual(clean_common_bm_typos("Proses menyederhanakan aliran kerja"), "Proses mempermudah aliran kerja")
        self.assertEqual(clean_common_bm_typos("Kos diperkirakan meningkat"), "Kos dijangkakan meningkat")
        self.assertEqual(clean_common_bm_typos("KESETUJUAN telah dicapai"), "Persetujuan telah dicapai")
        self.assertEqual(clean_common_bm_typos("Mengperbetulkan rekod sistem"), "Memperbetulkan rekod sistem")
        self.assertEqual(clean_common_bm_typos("Sedikan laporan bulanan"), "Sediakan laporan bulanan")
        self.assertEqual(clean_common_bm_typos("Perkara ini dimahami bersama"), "Perkara ini difahami bersama")
        self.assertEqual(clean_common_bm_typos("Tarikh telah dipuktamadkan"), "Tarikh telah dimuktamadkan")

    # --- Round 2 Regression Tests ---
    def test_round2_sec3_negation_not_inverted_and_no_redundant_qualifier(self):
        transcript = (
            "Puan Nadia: Selamat pagi semua. Kita semak usul perbelanjaan hari ini.\n"
            "Puan Nadia: Cadangan perolehan kenderaan baharu tidak boleh diluluskan hari ini dan perlu dibentangkan untuk kelulusan Jawatankuasa Eksekutif terlebih dahulu.\n"
            "Encik Roslan: Kriteria teknikal akhir ditentukan oleh Jawatankuasa Spesifikasi untuk kelulusan akhir.\n"
            "Puan Nadia: Mesyuarat pasca-mortem ditangguhkan pada jam 11.27 pagi."
        )
        raw_json = {
            "title": "MESYUARAT SEMAKAN PEROLEHAN (SEKSYEN 2)",
            "perkara_dibincangkan": [
                {"tajuk": "Usul Perbelanjaan", "subpoints": ["Usul perolehan kenderaan baharu dan kriteria teknikal dibincangkan."]}
            ],
            "keputusan_mesyuarat": [
                "Diluluskan hari ini dan perlu dibentangkan kepada Jawatankuasa Eksekutif.",
                "Kriteria teknikal akhir ditentukan oleh Jawatankuasa Spesifikasi.",
                "Bajet iklan digital RM.",
                "Mesyuarat pasca-mortem ditangguhkan pada jam 11.27 pagi.",
            ],
            "tindakan_susulan": [],
            "penutup": "Mesyuarat pasca-mortem ditangguhkan pada jam 11.27 pagi.",
        }
        res = normalize_sv_minutes_pipeline(raw_json, transcript)
        # Title meta-tag stripped
        self.assertNotIn("SEKSYEN 2", res.title)
        # Negated sentence must NEVER invert to 'Diluluskan hari ini...'
        for d in res.keputusan_mesyuarat:
            self.assertFalse(d.lower().startswith("diluluskan hari ini"))
            self.assertNotRegex(d, r"\bRM\s*\.?$")
            self.assertNotIn("ditangguhkan", d.lower())
        # Full negated/pending statement should be preserved
        self.assertTrue(
            any("tidak boleh diluluskan" in d.lower() for d in res.keputusan_mesyuarat),
            f"Expected negated decision preserved, got: {res.keputusan_mesyuarat}",
        )

    def test_round2_commaless_delegation_and_chair_assignee_merge(self):
        transcript = (
            "Encik Iskandar: Selamat pagi. Kita semak pelan pelancaran minggu ini.\n"
            "Encik Iskandar: Farah sila edarkan pek media kepada rakan strategik sebelum Khamis.\n"
            "Puan Farah: Baik, saya akan edarkan pek media kepada rakan strategik sebelum hari Khamis.\n"
            "Encik Iskandar: Mesyuarat pasukan tamat pada jam 10.03 pagi."
        )
        _, indexed = index_transcript_lines(transcript)
        parsed = {
            "tindakan_susulan": [
                {
                    "what": "Mengedarkan pek media kepada rakan strategik",
                    "who": "Encik Iskandar",
                    "when": "Hari Khamis",
                    "line_id": "L002",
                    "quote": "Farah sila edarkan pek media kepada rakan strategik sebelum Khamis",
                }
            ]
        }
        grounded = ground_minutes_output(parsed, indexed)
        self.assertEqual(len(grounded["tindakan_susulan"]), 1)
        self.assertEqual(grounded["tindakan_susulan"][0]["pihak_berkaitan"], "Puan Farah")

        # Pipeline should also merge chair delegation + assignee confirmation into ONE row owned by Puan Farah
        raw_json = {
            "title": "MESYUARAT PELANCARAN",
            "perkara_dibincangkan": [
                {
                    "tajuk": "Pelan Pelancaran",
                    "subpoints": [
                        "Pelan pelancaran minggu ini dibincangkan.",
                        "Mesyuarat pasukan tamat pada jam 10.03 pagi.",
                    ],
                }
            ],
            "keputusan_mesyuarat": [],
            "tindakan_susulan": [
                {"tindakan": "Mengedarkan pek media kepada rakan strategik", "pihak_berkaitan": "Encik Iskandar", "sasaran_status": "Hari Khamis"},
                {"tindakan": "Mengedarkan pek media kepada rakan strategik", "pihak_berkaitan": "Puan Farah", "sasaran_status": "Hari Khamis"},
            ],
            "penutup": "Mesyuarat pasukan tamat pada jam 10.03 pagi.",
        }
        res = normalize_sv_minutes_pipeline(raw_json, transcript)
        self.assertEqual(len(res.tindakan_susulan), 1)
        self.assertEqual(res.tindakan_susulan[0].pihak_berkaitan, "Puan Farah")
        # Adjournment line blocked from Section 2
        for tp in res.perkara_dibincangkan:
            for sp in tp.subpoints:
                self.assertNotIn("tamat pada jam 10.03", sp.lower())

    def test_round2_past_chronology_bare_floor_and_one_word_doc_cleanup_rejected(self):
        transcript = (
            "Encik Hafiz: Selamat pagi. Kita semak garis masa insiden semalam.\n"
            "Puan Liyana: Pada jam 9.14 malam, sistem pemantauan mengeluarkan amaran beban tinggi.\n"
            "Encik Hafiz: Liyana, sila bentangkan slaid status integrasi terkini sekarang.\n"
            "Puan Liyana: Saya akan menyiapkan laporan punca masalah sebelum Jumaat.\n"
            "Encik Hafiz: Taklimat penutupan audit ditangguhkan ke jam 3.26 petang."
        )
        _, indexed = index_transcript_lines(transcript)
        parsed = {
            "tindakan_susulan": [
                {
                    "what": "Sistem pemantauan mengeluarkan amaran beban tinggi",
                    "who": "Puan Liyana",
                    "when": "Jam 9.14 malam",
                    "line_id": "L002",
                    "quote": "Pada jam 9.14 malam, sistem pemantauan mengeluarkan amaran beban tinggi",
                },
                {
                    "what": "Bentangkan slaid status integrasi terkini",
                    "who": "Puan Liyana",
                    "when": "Tidak dinyatakan",
                    "line_id": "L003",
                    "quote": "sila bentangkan slaid status integrasi terkini sekarang",
                },
                {
                    "what": "Menyiapkan laporan punca masalah sistem",
                    "who": "Puan Liyana",
                    "when": "Hari Jumaat",
                    "line_id": "L004",
                    "quote": "Saya akan menyiapkan laporan punca masalah sebelum Jumaat",
                },
            ]
        }
        grounded = ground_minutes_output(parsed, indexed)
        self.assertEqual(len(grounded["tindakan_susulan"]), 1)
        self.assertIn("laporan punca masalah", grounded["tindakan_susulan"][0]["tindakan"].lower())

        # Also verify 1-word task after clean_doc_action_task ('Pengesahan oleh Encik Hafiz pada hari Jumaat' -> 'Pengesahan') is dropped
        raw_json = {
            "title": "MESYUARAT INSIDEN",
            "perkara_dibincangkan": [
                {"tajuk": "Garis Masa Insiden", "subpoints": ["Garis masa insiden dibincangkan."]}
            ],
            "keputusan_mesyuarat": [
                "Taklimat penutupan audit ditangguhkan ke jam 3.26 petang.",
            ],
            "tindakan_susulan": [
                {"tindakan": "Pengesahan oleh Encik Hafiz pada hari Jumaat", "pihak_berkaitan": "Encik Hafiz", "sasaran_status": "Hari Jumaat"},
                {"tindakan": "Bentangkan slaid status integrasi terkini", "pihak_berkaitan": "Puan Liyana", "sasaran_status": "Tidak dinyatakan"},
                {"tindakan": "Menyiapkan laporan punca masalah sistem", "pihak_berkaitan": "Puan Liyana", "sasaran_status": "Hari Jumaat"},
            ],
            "penutup": "Taklimat penutupan audit ditangguhkan ke jam 3.26 petang.",
        }
        res = normalize_sv_minutes_pipeline(raw_json, transcript)
        self.assertEqual(len(res.tindakan_susulan), 1)
        self.assertEqual(res.tindakan_susulan[0].bil, "01")
        self.assertIn("laporan punca masalah", res.tindakan_susulan[0].tindakan.lower())
        for d in res.keputusan_mesyuarat:
            self.assertNotIn("ditangguhkan", d.lower())

    def test_round2_latex_truncation_speaker_saya_and_reordered_closing(self):
        transcript = (
            "Puan Mariam: Selamat pagi. Pembekal akan hantar bungkusan pada 25 Disember.\n"
            "Encik Daniel: Pembekal akan hantar pada 25 Disember, jadi saya akan semak dokumen penghantaran esok. Hantar salinan kepada saya.\n"
            "Puan Mariam: Cadangan pencegahan merangkumi kemas kini halaman status awam supaya pelanggan dimaklumkan segera pada $UTC+8$.\n"
            "Puan Mariam: Kita jumpa lagi sesi raptai pada 15 Januari 2027, mesyuarat ditangguhkan jam 12.02 tengah hari."
        )
        raw_json = {
            "title": "MESYUARAT OPERASI (BAHAGIAN 1)",
            "perkara_dibincangkan": [
                {
                    "tajuk": "Cadangan Penceg",
                    "subpoints": [
                        "Kemas kini halaman status awam sup",
                        "Notifikasi dijadualkan mengikut zon $UTC+8$",
                    ],
                }
            ],
            "keputusan_mesyuarat": [
                "Semua waktu operasi diselaraskan kepada zon $UTC+8$ bagi semua cawangan.",
            ],
            "tindakan_susulan": [
                {
                    "tindakan": "Menghantar salinan dokumen penghantaran kepada saya",
                    "pihak_berkaitan": "Encik Daniel",
                    "sasaran_status": "Esok",
                }
            ],
            # LLM reordered the rehearsal date after the adjournment time!
            "penutup": "Mesyuarat ditangguhkan jam 12.02 tengah hari pada 15 Januari 2027.",
        }
        res = normalize_sv_minutes_pipeline(raw_json, transcript)
        self.assertNotIn("BAHAGIAN 1", res.title)
        # No $UTC+8$ in Sec 2 or Sec 3; trailing period on S2; no mid-word truncation 'Penceg' or 'sup'
        for tp in res.perkara_dibincangkan:
            self.assertNotIn("Penceg", tp.tajuk)
            for sp in tp.subpoints:
                self.assertNotIn("$UTC+8$", sp)
                self.assertFalse(sp.endswith(" sup."))
                self.assertTrue(sp.endswith("."))
        for d in res.keputusan_mesyuarat:
            self.assertNotIn("$UTC+8$", d)
        # Speaker-accurate 'saya' -> Encik Daniel (NOT pengerusi)
        self.assertTrue(len(res.tindakan_susulan) >= 1)
        self.assertIn("Encik Daniel", res.tindakan_susulan[0].tindakan)
        self.assertNotIn("pengerusi", res.tindakan_susulan[0].tindakan.lower())
        # Deadline isolated to Esok (not 25 Disember)
        self.assertEqual(res.tindakan_susulan[0].sasaran_status, "Esok")
        # Reordered rehearsal date 15 Januari 2027 must NOT bleed into Section 5
        self.assertNotIn("15 Januari", res.penutup)
        self.assertIn("12.02 tengah hari", res.penutup)

    # --- Round 3 Micro-Polish Tests ---
    def test_round3_colonless_ekstrak_title_and_rehearsal_date_title_guard(self):
        self.assertEqual(
            sanitize_meeting_title("EKSTRAK MESYUARAT SIRI 11 - PERBINCANGAN OPERASI"),
            "SIRI 11 - PERBINCANGAN OPERASI",
        )
        self.assertEqual(
            normalize_meeting_title_string("EKSTRAK MESYUARAT SIRI 11 - PERBINCANGAN OPERASI"),
            "SIRI 11 - PERBINCANGAN OPERASI",
        )

        # Closing-turn rehearsal date must NOT bleed into main document title
        transcript = (
            "Puan Zila: Selamat pagi semua ke Mesyuarat Penyelarasan Siaran Langsung pada 10 Disember 2026.\n"
            "Encik Haikal: Semua peralatan audio dan kamera telah diuji dengan baik.\n"
            "Puan Zila: Baik, kita jumpa lagi sesi raptai pada 15 Januari 2027, mesyuarat ditangguhkan jam 12.02 tengah hari."
        )
        raw_json = {
            "title": "15 JANUARI 2027 (SESI RAPTAI SIARAN LANGSUNG)",
            "perkara_dibincangkan": [
                {"tajuk": "Status Peralatan", "subpoints": ["Peralatan audio dan kamera telah diuji."]}
            ],
            "keputusan_mesyuarat": [],
            "tindakan_susulan": [],
            "penutup": "Mesyuarat ditangguhkan jam 12.02 tengah hari.",
        }
        res = normalize_sv_minutes_pipeline(raw_json, transcript)
        self.assertNotIn("15 JANUARI 2027", res.title)
        self.assertIn("SIARAN LANGSUNG", res.title)

    def test_round3_honorific_commaless_and_kamu_delegation_override(self):
        transcript = (
            "Puan Mariam: Selamat pagi. Kita semak pelan pelancaran dan pembangunan modul.\n"
            "Puan Mariam: Puan Intan sila rancang dan jadualkan latihan staf sebelum 28 Disember 2026.\n"
            "Puan Intan: Baik, saya akan merancang dan menjadualkan latihan staf sebelum 28 Disember 2026.\n"
            "Encik Arman: Baik Jason, kamu ambil tanggungjawab untuk membangunkan papan pemuka pemantauan sebelum 30 Disember 2026.\n"
            "Encik Jason: Difahami, saya akan membangunkan papan pemuka pemantauan sebelum 30 Disember 2026.\n"
            "Puan Mariam: Mesyuarat ditangguhkan jam 11.00 pagi."
        )
        _, indexed = index_transcript_lines(transcript)
        parsed = {
            "tindakan_susulan": [
                {
                    "what": "Merancang dan menjadualkan latihan staf",
                    "who": "Puan Mariam",
                    "when": "28 Disember 2026",
                    "line_id": "L002",
                    "quote": "Puan Intan sila rancang dan jadualkan latihan staf sebelum 28 Disember 2026",
                },
                {
                    "what": "Membangunkan papan pemuka pemantauan sistem",
                    "who": "Encik Arman",
                    "when": "30 Disember 2026",
                    "line_id": "L004",
                    "quote": "Baik Jason, kamu ambil tanggungjawab untuk membangunkan papan pemuka pemantauan sebelum 30 Disember 2026",
                },
            ]
        }
        grounded = ground_minutes_output(parsed, indexed)
        self.assertEqual(len(grounded["tindakan_susulan"]), 2)
        self.assertEqual(grounded["tindakan_susulan"][0]["pihak_berkaitan"], "Puan Intan")
        self.assertIn("Jason", grounded["tindakan_susulan"][1]["pihak_berkaitan"])

        # Pipeline deduplication: chair delegation + assignee confirmation must merge into 1 row per task
        raw_json = {
            "title": "MESYUARAT PELANCARAN MODUL",
            "perkara_dibincangkan": [
                {"tajuk": "Pelan Pelancaran", "subpoints": ["Latihan staf dan papan pemuka dibincangkan."]}
            ],
            "keputusan_mesyuarat": [],
            "tindakan_susulan": [
                {"tindakan": "Merancang dan menjadualkan latihan staf", "pihak_berkaitan": "Puan Mariam", "sasaran_status": "28 Disember 2026"},
                {"tindakan": "Merancang dan menjadualkan latihan staf", "pihak_berkaitan": "Puan Intan", "sasaran_status": "28 Disember 2026"},
            ],
            "penutup": "Mesyuarat ditangguhkan jam 11.00 pagi.",
        }
        res = normalize_sv_minutes_pipeline(raw_json, transcript)
        intan_rows = [a for a in res.tindakan_susulan if "intan" in a.pihak_berkaitan.lower()]
        mariam_rows = [a for a in res.tindakan_susulan if "mariam" in a.pihak_berkaitan.lower()]
        self.assertEqual(len(intan_rows), 1)
        self.assertEqual(len(mariam_rows), 0)

    def test_round3_dangling_heading_aux_and_ditentukan_oleh_suffix_and_chunked_recovery(self):
        transcript = (
            "Puan Salma: Selamat pagi semua. Hari ini 20 Disember 2026 kita semak tender dan operasi.\n"
            "Encik Razif: Kriteria teknikal akhir ditentukan oleh Jawatankuasa Spesifikasi dan menunggu kelulusan akhir Jawatankuasa Spesifikasi.\n"
            "Encik Razif: Saya akan menyiapkan semakan awal kontrak sebelum 24 Disember 2026.\n"
            "Puan Salma: Dokumentasi API baharu akan dikongsikan kepada rakan integrasi sebelum 26 Disember 2026.\n"
            "Encik Razif: Saya ambil alih tugas penyelarasan vendor dan akan siapkan laporan penilaian sebelum 30 Disember 2026.\n"
            "Puan Salma: Semua jadual mengikut zon $UTC+8$.\n"
            "Puan Salma: Mesyuarat ditangguhkan jam 12.00 tengah hari."
        )
        raw_json = {
            "title": "MESYUARAT TENDER DAN OPERASI",
            "perkara_dibincangkan": [
                {
                    "tajuk": "Integrasi dengan Rakan Bank Telah",
                    "subpoints": ["Integrasi dengan rakan bank diselaraskan mengikut zon $UTC+8$"],
                },
                {
                    "tajuk": "Usul untuk Kelulusan Hari",
                    "subpoints": ["Usul bajet dibentangkan untuk semakan."],
                },
                {
                    "tajuk": "Pembida Wajib Mempunyai",
                    "subpoints": ["Pembida wajib mempunyai sijil pematuhan sah."],
                },
            ],
            "keputusan_mesyuarat": [
                "Kriteria teknikal akhir ditentukan oleh Jawatankuasa Spesifikasi.",
                "Semua jadual operasi menggunakan zon $UTC+8$.",
            ],
            # Simulate 4B LLM dropping Razif's second explicit calendar-date commitment and Salma's passive commitment
            "tindakan_susulan": [
                {"tindakan": "Menyiapkan semakan awal kontrak pembekal", "pihak_berkaitan": "Encik Razif", "sasaran_status": "24 Disember 2026"},
            ],
            "penutup": "Mesyuarat ditangguhkan jam 12.00 tengah hari.",
        }
        res = normalize_sv_minutes_pipeline(raw_json, transcript)
        # Dangling auxiliary/verb heading tails trimmed & $UTC+8$ stripped + trailing '.'
        for tp in res.perkara_dibincangkan:
            last_w = tp.tajuk.split()[-1].lower()
            self.assertNotIn(last_w, {"telah", "hari", "mempunyai", "akan", "sedang", "boleh"})
            for sp in tp.subpoints:
                self.assertNotIn("$UTC+8$", sp)
                self.assertTrue(sp.endswith("."))
        # Section 3: no redundant '(tertakluk kepada ...)' on 'ditentukan oleh Jawatankuasa Spesifikasi' & no '$UTC+8$'
        for d in res.keputusan_mesyuarat:
            self.assertNotIn("$UTC+8$", d)
            if "ditentukan oleh jawatankuasa spesifikasi" in d.lower():
                self.assertNotIn("tertakluk kepada", d.lower())
        # Full-transcript commitment recovery: Razif's 30 Disember 2026 commitment AND Salma's 26 Disember 2026 passive commitment recovered
        all_dls = {a.sasaran_status for a in res.tindakan_susulan}
        self.assertIn("24 Disember 2026", all_dls)
        self.assertIn("30 Disember 2026", all_dls)
        self.assertIn("26 Disember 2026", all_dls)

    def test_round3_pdf_no_blank_ghost_row(self):
        import tempfile
        from pdf_generator import build_meeting_pdf

        with tempfile.TemporaryDirectory() as tmpd:
            out_pdf = os.path.join(tmpd, "test_no_ghost.pdf")
            data = {
                "title": "MESYUARAT UJIAN PDF",
                "metadata": {"tarikh_masa": "20 Disember 2026"},
                "ucapan_pengerusi": ["Pengerusi memulakan mesyuarat."],
                "perkara_dibincangkan": [{"tajuk": "Status Semasa", "subpoints": ["Semua sistem beroperasi normal."]}],
                "keputusan_mesyuarat": ["Mesyuarat mengambil maklum status semasa."],
                "tindakan_susulan": [
                    {"bil": "01", "tindakan": "Menyiapkan laporan audit bulanan sistem", "pihak_berkaitan": "Encik Ali", "sasaran_status": "30 Disember 2026"},
                    {"bil": "02", "tindakan": "   ", "pihak_berkaitan": "", "sasaran_status": ""},
                    {"bil": "03", "tindakan": "", "pihak_berkaitan": "Tidak dinyatakan", "sasaran_status": "Tidak dinyatakan"},
                ],
                "penutup": "Mesyuarat ditangguhkan jam 11.00 pagi.",
            }
            path = build_meeting_pdf(output_path=out_pdf, title=data["title"], data=data)
            self.assertTrue(os.path.exists(path))
            self.assertGreater(os.path.getsize(path), 1000)

    # --- Round 4 Surgical Hotfix Tests (M08 + M02) ---
    def test_round4_m08_paraphrased_chronology_past_summary_and_mixed_future_commitment(self):
        transcript = (
            "Puan Hajar: Selamat pagi semua. Mesyuarat diadakan pada 22 Disember 2026 bagi semakan gangguan sistem.\n"
            "Encik Firdaus: Pada jam 9.14 malam 19 Disember, sistem pemantauan mengesan kelewatan sambungan pangkalan data.\n"
            "Encik Firdaus: Pada jam 9.18 malam, gerbang pembayaran mencatat ralat tamat masa secara berterusan.\n"
            "Encik Firdaus: Pada jam 9.46 malam, perkhidmatan pulih sepenuhnya selepas penskalaan pelayan.\n"
            "Puan Aisyah: Pasukan sokongan sudah menghantar e-mel penjelasan dan semua pelanggan berjaya membuat bayaran semula pagi 20 Disember.\n"
            "Encik Firdaus: Ya, saya sendiri akan menyediakan laporan analisis punca insiden 19 Disember sebelum 24 Disember 2026.\n"
            "Puan Hajar: Mesyuarat ditangguhkan jam 11.30 pagi."
        )
        # 1. Grounding module tests
        _, indexed = index_transcript_lines(transcript)
        parsed = {
            "tindakan_susulan": [
                {
                    "what": "Mengira jumlah transaksi gagal dan menghantar e-mel penjelasan",
                    "who": "Puan Aisyah",
                    "when": "20 Disember",
                    "line_id": "L005",
                    "quote": "sudah menghantar e-mel penjelasan dan semua pelanggan berjaya membuat bayaran semula pagi 20 Disember",
                },
                {
                    "what": "Menyediakan laporan analisis punca insiden 19 Disember",
                    "who": "Encik Firdaus",
                    "when": "24 Disember 2026",
                    "line_id": "L006",
                    "quote": "Ya, saya sendiri akan menyediakan laporan analisis punca insiden 19 Disember sebelum 24 Disember 2026",
                },
            ]
        }
        grounded = ground_minutes_output(parsed, indexed)
        self.assertEqual(len(grounded["tindakan_susulan"]), 1)
        self.assertIn("analisis punca", grounded["tindakan_susulan"][0]["tindakan"].lower())
        self.assertEqual(grounded["tindakan_susulan"][0]["sasaran_status"], "24 Disember 2026")

        # 2. Full pipeline test: paraphrased chronology rows + completed past summary dropped; mixed 'saya sendiri akan' preserved
        raw_json = {
            "title": "MESYUARAT SEMAKAN GANGGUAN SISTEM",
            "perkara_dibincangkan": [
                {
                    "tajuk": "Cadangan",
                    "subpoints": [
                        "Supaya papan pemuka amaran dikemas kini mengikut zon $UTC+8$",
                    ],
                }
            ],
            "keputusan_mesyuarat": [],
            "tindakan_susulan": [
                {
                    "tindakan": "Mengesahkan kronologi insiden pada malam 19 Disember",
                    "pihak_berkaitan": "Encik Firdaus",
                    "sasaran_status": "24 Disember 2026",
                },
                {
                    "tindakan": "Mengesahkan gerbang pembayaran mencatat ralat tamat masa",
                    "pihak_berkaitan": "Encik Firdaus",
                    "sasaran_status": "Jam 9.18 malam",
                },
                {
                    "tindakan": "Mengesahkan perkhidmatan pulih sepenuhnya selepas penskalaan",
                    "pihak_berkaitan": "Encik Firdaus",
                    "sasaran_status": "Jam 9.46 malam",
                },
                {
                    "tindakan": "Mengira jumlah transaksi gagal dan menghantar e-mel penjelasan",
                    "pihak_berkaitan": "Puan Aisyah",
                    "sasaran_status": "Tidak dinyatakan",
                },
            ],
            "penutup": "Mesyuarat ditangguhkan jam 11.30 pagi.",
        }
        res = normalize_sv_minutes_pipeline(raw_json, transcript)
        # Only Firdaus's 'saya sendiri akan menyediakan laporan analisis punca insiden 19 Disember sebelum 24 Disember 2026' should survive!
        self.assertEqual(len(res.tindakan_susulan), 1)
        self.assertEqual(res.tindakan_susulan[0].pihak_berkaitan, "Encik Firdaus")
        self.assertEqual(res.tindakan_susulan[0].sasaran_status, "24 Disember 2026")
        self.assertIn("laporan analisis punca", res.tindakan_susulan[0].tindakan.lower())

        # Section 2 polish: 1-word heading 'Cadangan' expanded, 'Supaya ...' fixed, '$UTC+8$' stripped + trailing '.'
        self.assertTrue(len(res.perkara_dibincangkan) >= 1)
        for tp in res.perkara_dibincangkan:
            self.assertGreater(len(tp.tajuk.split()), 1)
            for sp in tp.subpoints:
                self.assertFalse(sp.lower().startswith("supaya "))
                self.assertNotIn("$UTC+8$", sp)
                self.assertTrue(sp.endswith("."))


if __name__ == "__main__":
    unittest.main()
