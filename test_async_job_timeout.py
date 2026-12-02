import os
import sys
import time
import tempfile
import unittest
from unittest.mock import patch

AI_SERVICE_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "ai-service")
if AI_SERVICE_DIR not in sys.path:
    sys.path.insert(0, AI_SERVICE_DIR)

from fastapi.testclient import TestClient
import main as ai_main


class TestAsyncJobTimeout(unittest.TestCase):
    def test_slow_transcribe_returns_async_status_and_completes_on_poll(self):
        """
        Verify that a slow transcription job:
        1. Returns HTTP 200 with status 'queued' or 'processing' and a valid job_id immediately
           without hitting a synchronous timeout.
        2. Transitions cleanly to status 'completed' when polling GET /api/v1/jobs/{job_id}
           with full VTT metadata, download URL, canvas URL, and transcript preview.
        """
        def fake_slow_transcribe(file_path, language=None):
            time.sleep(0.45)
            segments = [
                {"start": 0.0, "end": 4.2, "speaker": "Speaker_1", "text": "Selamat pagi semua."},
                {"start": 4.5, "end": 9.8, "speaker": "Speaker_2", "text": "Mesyuarat bermula sekarang."},
            ]
            full_text = "Speaker_1: Selamat pagi semua.\nSpeaker_2: Mesyuarat bermula sekarang."
            return segments, full_text, 9.8, "ms", "mock-asr", None

        with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as tf:
            tf.write(b"RIFF\x24\x00\x00\x00WAVEfmt ")
            tmp_audio = tf.name

        try:
            with TestClient(ai_main.app) as client, \
                 patch.dict(os.environ, {"TOOL_FAST_PATH_TIMEOUT_SECONDS": "0.1"}), \
                 patch.object(ai_main, "_transcribe_sync_with_meta", side_effect=fake_slow_transcribe), \
                 patch.object(ai_main, "_upload_vtt_to_nextcloud", return_value=(False, None)), \
                 patch.object(ai_main, "find_target_file", return_value=tmp_audio):
                t0 = time.perf_counter()
                resp = client.post(
                    "/api/v1/tools/transcribe-to-vtt",
                    json={"file_name": os.path.basename(tmp_audio)},
                )
                elapsed = time.perf_counter() - t0

                self.assertEqual(resp.status_code, 200, resp.text)
                self.assertLess(elapsed, 0.35, f"Expected fast async return, took {elapsed:.2f}s")
                data = resp.json()
                self.assertTrue(data["success"])
                self.assertIn(data["status"], ("queued", "processing"))
                self.assertTrue(data["job_id"])
                self.assertIn(f"/api/v1/jobs/{data['job_id']}", data["status_url"])
                self.assertEqual(data["filename"], os.path.basename(tmp_audio))

                job_id = data["job_id"]
                final_data = None
                for _ in range(30):
                    poll_resp = client.get(f"/api/v1/jobs/{job_id}")
                    self.assertEqual(poll_resp.status_code, 200, poll_resp.text)
                    poll_json = poll_resp.json()
                    if poll_json["status"] == "completed":
                        final_data = poll_json
                        break
                    self.assertIn(poll_json["status"], ("queued", "processing"))
                    time.sleep(0.1)

                self.assertIsNotNone(final_data, "Background job did not transition to completed in time")
                self.assertEqual(final_data["status"], "completed")
                self.assertEqual(final_data["job_id"], job_id)
                self.assertEqual(final_data["language"], "ms")
                self.assertEqual(final_data["segment_count"], 2)
                self.assertAlmostEqual(final_data["duration_seconds"], 9.8, places=1)
                self.assertIn("/api/v1/vtt/", final_data["vtt_download_url"])
                self.assertIn("/api/v1/canvas/", final_data["canvas_url"])
                self.assertIn("WEBVTT", final_data["preview"])
                self.assertIn("Selamat pagi semua.", final_data["preview"])
                self.assertIsNone(final_data["error"])

                # Verify reload/re-poll still returns the persisted completed result
                reload_resp = client.get(f"/api/v1/jobs/{job_id}")
                self.assertEqual(reload_resp.status_code, 200)
                self.assertEqual(reload_resp.json()["status"], "completed")
                self.assertEqual(reload_resp.json()["vtt_download_url"], final_data["vtt_download_url"])
        finally:
            if os.path.exists(tmp_audio):
                try:
                    os.unlink(tmp_audio)
                except OSError:
                    pass


if __name__ == "__main__":
    unittest.main()
