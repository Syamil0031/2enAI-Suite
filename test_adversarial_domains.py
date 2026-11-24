"""
Adversarial Domain-Agnostic Test Suite
Validates that unseen meeting topics (Technical, Academic, Legal, Casual)
parse cleanly, assign correct speakers, ground metadata, and generate valid PDF/Word files.
"""

import os
import sys
import unittest

BASE_DIR = os.path.abspath(os.path.dirname(__file__))
AI_SERVICE_DIR = os.path.join(BASE_DIR, "ai-service")
if AI_SERVICE_DIR not in sys.path:
    sys.path.insert(0, AI_SERVICE_DIR)

import main
from main import normalize_sv_minutes_pipeline
from pdf_generator import build_meeting_pdf
from docx_generator import build_meeting_docx


class TestAdversarialUnseenDomains(unittest.TestCase):
    """Tests 4 diverse, completely unseen meeting domains."""

    def test_domain_1_academic_curriculum_review(self):
        """Domain: Academic faculty curriculum syllabus update."""
        transcript = (
            "Prof. Madya Dr. Noraini (Dekan): Assalamualaikum dan salam sejahtera. Agenda mesyuarat fakulti hari ini "
            "adalah menyemak silibus baharu bagi program Kecerdasan Buatan dan Sains Data.\n"
            "Dr. Khairul (Ketua Program AI): Pasukan saya sedang mengemas kini modul pembelajaran mesin mendalam.\n"
            "Prof. Madya Dr. Noraini (Dekan): Bagus Dr. Khairul. Bilakah modul itu boleh diserahkan?\n"
            "Dr. Khairul (Ketua Program AI): Saya akan serahkan draf sukatan pelajaran sebelum hari Isnin depan.\n"
            "Puan Salmah (Pegawai Peperiksaan): Pihak saya akan menyediakan jadual pengesahan senat menjelang akhir bulan ini.\n"
            "Prof. Madya Dr. Noraini (Dekan): Terima kasih semua. Mesyuarat senat fakulti ditangguhkan."
        )
        raw_json = {
            "title": "MESYUARAT SEMAKAN SILIBUS FAKULTI SAINS KOMPUTER",
            "metadata": {
                "tarikh_masa": "Tidak dinyatakan dengan jelas dalam transkrip",
                "tempat_platform": "Bilik Mesyuarat Senat Fakulti",
                "pengerusi_kehadiran": "Prof. Madya Dr. Noraini (Dekan), Dr. Khairul (Ketua Program AI), Puan Salmah (Pegawai Peperiksaan)",
                "fokus_mesyuarat": "Semakan silibus program Kecerdasan Buatan dan Sains Data"
            },
            "ucapan_pengerusi": [
                "Prof. Madya Dr. Noraini memulakan mesyuarat dengan mengalu-alukan kehadiran ahli jawatankuasa kurikulum."
            ],
            "perkara_dibincangkan": [
                {
                    "tajuk": "Semakan Silibus Program AI",
                    "subpoints": [
                        "Pengemaskinian modul pembelajaran mesin mendalam.",
                        "Penyediaan jadual pengesahan senat bagi program baharu."
                    ]
                }
            ],
            "keputusan_mesyuarat": [
                "Persetujuan pengemaskinian sukatan pelajaran dan penyelarasan jadual senat."
            ],
            "tindakan_susulan": [
                {
                    "tindakan": "Serahkan draf sukatan pelajaran modul pembelajaran mesin",
                    "pihak_berkaitan": "Dr. Khairul (Ketua Program AI)",
                    "sasaran_status": "Hari Isnin depan"
                },
                {
                    "tindakan": "Sediakan jadual pengesahan senat",
                    "pihak_berkaitan": "Puan Salmah (Pegawai Peperiksaan)",
                    "sasaran_status": "Akhir bulan ini"
                }
            ],
            "penutup": "Mesyuarat senat fakulti ditangguhkan dengan ucapan penghargaan."
        }

        res = normalize_sv_minutes_pipeline(raw_json, transcript)
        self.assertEqual(len(res.tindakan_susulan), 2)
        self.assertEqual(res.tindakan_susulan[0].pihak_berkaitan, "Dr. Khairul (Ketua Program AI)")
        self.assertIn("Isnin", res.tindakan_susulan[0].sasaran_status)
        self.assertEqual(res.tindakan_susulan[1].pihak_berkaitan, "Puan Salmah (Pegawai Peperiksaan)")

        # Verify PDF build
        pdf_path = os.path.join(BASE_DIR, "scratch", "test_domain_academic.pdf")
        build_meeting_pdf(pdf_path, res.title, data=res.model_dump())
        self.assertTrue(os.path.exists(pdf_path))
        self.assertGreater(os.path.getsize(pdf_path), 2000)
        os.unlink(pdf_path)

    def test_domain_2_legal_contract_dispute(self):
        """Domain: Legal compliance and intellectual property review."""
        transcript = (
            "Peguam Negara / Penasihat Undang-undang: Sesi rundingan klausa indemniti dan harta intelek dimulakan.\n"
            "Encik Tan: Pihak kami menolak had liabiliti tanpa had yang dicadangkan oleh pembekal perisian.\n"
            "Cik Nadia (Peguam Korporat): Saya akan mendraf semula Klausa 14 berkaitan hak cipta kod sumber selewat-lewatnya hari Jumaat ini.\n"
            "Encik Tan: Saya setuju. Mesyuarat perundangan ditamatkan."
        )
        raw_json = {
            "title": "MESYUARAT KAJIAN KONTRAK DAN LIABILITI PERUNDANGAN",
            "metadata": {
                "tarikh_masa": "Tidak dinyatakan",
                "tempat_platform": "Tidak dinyatakan",
                "pengerusi_kehadiran": "Penasihat Undang-undang, Encik Tan, Cik Nadia (Peguam Korporat)",
                "fokus_mesyuarat": "Rundingan klausa indemniti dan harta intelek"
            },
            "ucapan_pengerusi": ["Penasihat Undang-undang memulakan sesi rundingan perundangan."],
            "perkara_dibincangkan": [
                {
                    "tajuk": "Klausa Indemniti dan Harta Intelek",
                    "subpoints": [
                        "Penolakan terhadap klausa had liabiliti tanpa had pembekal perisian.",
                        "Keperluan meminda Klausa 14 mengenai hak cipta kod sumber."
                    ]
                }
            ],
            "keputusan_mesyuarat": [
                "Persetujuan penolakan liabiliti tanpa had dan semakan Klausa 14."
            ],
            "tindakan_susulan": [
                {
                    "tindakan": "Draf semula Klausa 14 berkaitan hak cipta kod sumber",
                    "pihak_berkaitan": "Cik Nadia (Peguam Korporat)",
                    "sasaran_status": "Hari Jumaat ini"
                }
            ],
            "penutup": "Mesyuarat perundangan ditamatkan dengan persetujuan bersama."
        }

        res = normalize_sv_minutes_pipeline(raw_json, transcript)
        self.assertEqual(len(res.tindakan_susulan), 1)
        self.assertEqual(res.tindakan_susulan[0].pihak_berkaitan, "Cik Nadia (Peguam Korporat)")
        self.assertIn("Jumaat", res.tindakan_susulan[0].sasaran_status)

        # Verify Word DOCX build
        docx_path = os.path.join(BASE_DIR, "scratch", "test_domain_legal.docx")
        build_meeting_docx(docx_path, res.title, data=res.model_dump())
        self.assertTrue(os.path.exists(docx_path))
        self.assertGreater(os.path.getsize(docx_path), 2000)
        os.unlink(docx_path)

    def test_domain_3_casual_sync_no_actions(self):
        """Domain: Casual team morning standup with zero action items."""
        transcript = (
            "Ali: Selamat pagi kawan-kawan. Hari ini cuma perkongsian maklumat ringkas tentang pencapaian suku tahun.\n"
            "Muthu: Semua metrik operasi berjalan lancar dan tiada sebarang isu kecemasan.\n"
            "Chong: Sama juga di bahagian sokongan, semua tiket terkawal.\n"
            "Ali: Terima kasih semua atas komitmen, mesyuarat selesai."
        )
        raw_json = {
            "title": "SESI PERKONGSIAN MAKLUMAT OPERASI HARIAN",
            "metadata": {
                "tarikh_masa": "Tidak dinyatakan dengan jelas dalam transkrip",
                "tempat_platform": "Tidak dinyatakan dengan jelas dalam transkrip",
                "pengerusi_kehadiran": "Ali, Muthu, Chong",
                "fokus_mesyuarat": "Perkongsian maklumat ringkas pencapaian suku tahun"
            },
            "ucapan_pengerusi": ["Ali mengalu-alukan rakan sekerja pada sesi pagi."],
            "perkara_dibincangkan": [
                {
                    "tajuk": "Status Operasi Semasa",
                    "subpoints": [
                        "Metrik operasi berjalan lancar tanpa isu kecemasan.",
                        "Semua tiket di bahagian sokongan berada dalam keadaan terkawal."
                    ]
                }
            ],
            "keputusan_mesyuarat": [
                "Pengesahan status operasi berada dalam keadaan stabil dan terkawal."
            ],
            "tindakan_susulan": [],
            "penutup": "Mesyuarat selesai dengan ucapan terima kasih kepada semua peserta."
        }

        res = normalize_sv_minutes_pipeline(raw_json, transcript)
        self.assertEqual(len(res.tindakan_susulan), 0)
        self.assertEqual(len(res.keputusan_mesyuarat), 1)
        self.assertIn("Ali", res.metadata.pengerusi_kehadiran)

    def test_domain_4_manglish_technical_devops(self):
        """Domain: Manglish DevOps cluster troubleshooting sync."""
        transcript = (
            "Kavitha (DevOps Lead): Morning team. Cluster k8s kat production ada spike latency tadi.\n"
            "Sufian (Cloud Engineer): Ah yes, I checked the pod logs. Connection pool exhausted.\n"
            "Kavitha (DevOps Lead): Can you scale the replica count and patch the config?\n"
            "Sufian (Cloud Engineer): Boleh, saya akan apply helm chart patch and restart ingress pods sebelum jam 5:00 petang hari ini.\n"
            "Kavitha (DevOps Lead): Awesome. Sesi tamat."
        )
        raw_json = {
            "title": "SESI TROUBLESHOOTING LATENCY KUBERNETES PRODUCTION",
            "metadata": {
                "tarikh_masa": "Tidak dinyatakan",
                "tempat_platform": "Tidak dinyatakan",
                "pengerusi_kehadiran": "Kavitha (DevOps Lead), Sufian (Cloud Engineer)",
                "fokus_mesyuarat": "Isu spike latency pada cluster k8s production"
            },
            "ucapan_pengerusi": ["Kavitha memulakan sesi mengenai isu latensi kluster produksi."],
            "perkara_dibincangkan": [
                {
                    "tajuk": "Analisis Latensi Kluster Kubernetes",
                    "subpoints": [
                        "Semakan log mendapati pangkalan sambungan (connection pool) kehabisan slot.",
                        "Keperluan mengemas kini carta Helm dan memulakan semula pods ingress."
                    ]
                }
            ],
            "keputusan_mesyuarat": [
                "Persetujuan penskalaan bilangan replika dan kemas kini konfigurasi ingress."
            ],
            "tindakan_susulan": [
                {
                    "tindakan": "Apply helm chart patch and restart ingress pods",
                    "pihak_berkaitan": "Sufian (Cloud Engineer)",
                    "sasaran_status": "Hari ini"
                }
            ],
            "penutup": "Sesi tamat."
        }

        res = normalize_sv_minutes_pipeline(raw_json, transcript)
        self.assertEqual(len(res.tindakan_susulan), 1)
        self.assertEqual(res.tindakan_susulan[0].pihak_berkaitan, "Sufian (Cloud Engineer)")
        self.assertIn("Hari ini", res.tindakan_susulan[0].sasaran_status)


if __name__ == "__main__":
    unittest.main()
