# Temporal ASR Workflow Comparison: `faster-whisper` vs. `Scicom-intl/Tiny-Malaysian-STT-Transducer`

## 1. Test Audio
- **File:** `sudirman_16k.wav` (Real Malaysian Malay narration about Sudirman, `120.34s` / 2 minutes, 16kHz mono WAV)
- **Pipeline:** `asr-api` (`:8081`) → Temporal (`:7233`, Web UI `:8233`) → `asr-tools` (`:8082` + `persistent_worker.py`) → Nextcloud (`:8088`)

## 2. Temporal Workflow Summary

| Metric | Run 1: `faster-whisper` (`small`, `cuda`) | Run 2: `Scicom-intl/Tiny-Malaysian-STT-Transducer` (`sherpa-onnx` int8 CPU) |
| :--- | :--- | :--- |
| **Workflow ID** | `asr-job-259d857c-2d14-4754-9c83-78d8afb77031` | `asr-job-82e073aa-1a6f-4539-a8c6-d6d1d8a7da1b` |
| **Run ID** | `01a24f36-ce21-7d5e-bbb9-1f17019cb9c5` | `01a24f3a-9655-7076-abc0-2f2fc55fb6e9` |
| **Temporal Status** | `COMPLETED` | `COMPLETED` |
| **Workflow Duration (Temporal)** | `3m 01s` (`181.4s`) | **`1m 47s` (`107.7s`)** *(40% faster)* |
| **ASR GPU VRAM** | ~500–820 MB (CUDA) | **0 MB VRAM** (CPU int8) |
| **Published VTT Cues** | 3 cues (`228 bytes`) | **26 cues (`3,381 bytes`)** |
| **VTT Output File** | `01_faster_whisper.vtt` | `02_scicom_transducer.vtt` |
| **Temporal UI URL** | `http://localhost:8233/namespaces/default/workflows/asr-job-259d857c-2d14-4754-9c83-78d8afb77031/01a24f36-ce21-7d5e-bbb9-1f17019cb9c5/history` | `http://localhost:8233/namespaces/default/workflows/asr-job-82e073aa-1a6f-4539-a8c6-d6d1d8a7da1b/01a24f3a-9655-7076-abc0-2f2fc55fb6e9/history` |

## 3. Key Transcript Differences
- **`faster-whisper` (Run 1):** Because `faster-whisper (small)` produced low-confidence / flagged Malay segments on the real recording, the `asr-tools` quality acceptance gate (`apply_acceptance`) withheld almost the entire 2-minute transcript, leaving only **3 short cues** (`228 bytes`).
- **`Scicom-intl/Tiny-Malaysian-STT-Transducer` (Run 2):** Transcribed the **entire 2-minute narration cleanly (26 cues, 3,381 bytes)** with `Speaker_1:` diarization labels preserved, **40% faster end-to-end**, and using **0 MB GPU VRAM** (so local Ollama `qwen3:4b` never has to compete for the 4GB RTX 3050 Ti).

## 4. Included Deliverables (`tests/sv_temporal_submission/`)
1. `01_faster_whisper.vtt` — VTT output from Run 1 (`faster-whisper`)
2. `02_scicom_transducer.vtt` — VTT output from Run 2 (`Scicom-intl/Tiny-Malaysian-STT-Transducer`)
3. `01_temporal_workflows_list.png` — Temporal Web UI Workflows list showing both `COMPLETED` runs
4. `02_temporal_run1_faster_whisper.png` — Temporal Web UI detail & timeline for Run 1 (`faster-whisper`)
5. `03_temporal_run2_scicom_transducer.png` — Temporal Web UI detail & timeline for Run 2 (`scicom_transducer`)
6. `README_FOR_SV.md` — This summary document
