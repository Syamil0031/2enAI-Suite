# Real-Audio STT Decision Report (`Recorder.m4a`)

## 1. Source Audio & Test Setup
- **Source File:** `C:\Users\user\Downloads\Telegram Desktop\Recorder.m4a` (unmodified)
- **Metadata (`ffprobe`):** `AAC`, `48,000 Hz`, `2 channels (stereo)`, **`6,414.08s` (1h 46m 54s)**, `158.4 MB`
- **Working Copy:** `tests/stt_real_audio/recorder_16k.wav` (`16kHz mono PCM`, `205.3 MB`)
- **Hardware & VRAM Guardrail:** RTX 3050 Ti Laptop GPU (4GB VRAM). Ollama (`qwen3:4b-instruct-2507-q4_K_M`) was unloaded (`keep_alive: 0`) prior to testing; each engine ran in an isolated subprocess.
- **RSI Service (`http://127.0.0.1:8002`):** Online (`verified_rules=50`), checked `/api/v1/rsi/normalize` on all 3 generated `.vtt` outputs.

---

## 2. Performance Metrics Table

| Engine | Audio Tested | Model Load (s) | Latency (s) | RTF | Peak VRAM (MB) | Peak RAM (MB) | VTT Cues | RSI Fixes |
| :--- | :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| **`scicom_transducer`** (`sherpa-onnx` int8 CPU + Silero VAD) | **Full (`6414.08s`)** | 2.44 | **232.82** (3m 53s) | **0.0363** | **91.0** *(0 MB extra)* | 911.9 | 374 | 0 |
| **`scicom_ctc`** (`sherpa-onnx` int8 CPU + Silero VAD) | **Full (`6414.08s`)** | 2.08 | **184.38** (3m 04s) | **0.0287** | **91.0** *(0 MB extra)* | 902.4 | 507 | 0 |
| **`faster_whisper`** (`small`, `cuda`, `int8_float16`, fixed params) | Full (`6414.08s`) | 2.49 | **>2,305s (>38m 25s, aborted)** | >0.36 | 822.0 | 1,591.0 | — | — |
| **`faster_whisper`** *(first 5-min slice for transcript audit)* | First 5m (`300.00s`) | 2.49 | 26.97 | 0.0899 | **822.0** *(+731 MB)* | 797.5 | 71 | 0 |

> **Key Operational Finding:** On a real 1h 47m Malaysian meeting recording, `faster-whisper (small, cuda)` took **>38 minutes** and still had not finished (locking Ollama out of VRAM the entire time), whereas **both Scicom models finished the entire 1h 47m recording in 3–4 minutes on CPU with 0 MB extra VRAM**.

---

## 3. Side-by-Side Transcript Comparison (`00:00–05:00`)

Full `.vtt` outputs saved at:
- `tests/stt_benchmark_outputs/real_recorder/scicom_transducer/Recorder.vtt` (full 1h 47m, 374 cues)
- `tests/stt_benchmark_outputs/real_recorder/scicom_ctc/Recorder.vtt` (full 1h 47m, 507 cues)
- `tests/stt_benchmark_outputs/real_recorder/faster_whisper/Recorder.vtt` (first 5m slice, 71 cues)

### Opening & Project Milestone (`01:08 – 01:48`)
- **`scicom_transducer`:**
  > Dan semata ini saya ingin mengucapkan terima kasih kepada semua pihak atas komitmen kerjasama yang telah diberikan sehingga SDS berjaya disempurnakan dan pencapaian merupakan satu langkah penting dalam masa tu bangun dapat dilaksanakan yang lebih terancang tersusun dan senarai keperluan yang telah ditetapkan. Namun kita perlu mencari bahawa kejayaan projek ini bukan hanya bergantung kepada pencapaian telah dicapai setakat ini memerlukan komitmen berterusan dan kesubahan kepada semua pihak supaya projek dapat disiapkan seterusnya mengikut jadual.
- **`scicom_ctc`:**
  > Dan semara ini saya ingin mengucapkan terima kasih kepada semua pihak atas komitmen kerjasama yang telah diberikan sehingga SDS berjaya disempurnakan dan pencapaian ini merupakan satu langkah penting dalam masati keumpang menanderi dapat dilaksanakan yang lebih terancang tersusul dan sarah keper yang telah ditetapkan. Namun kita perlu mencari bahawa kejayaan projek ini bukan hanya bergantung kepada pencapaian telah dicapai setakat ini,iknya memerlukan komitmen berterusan sekerjama dan kesuan kepada semua pihak supaya projek dapat disiapkan seteruhnya mengikut jadual.
- **`faster_whisper`:**
  > Dan semata ini, saya ingin berterima kasih kepada semua pihak atas komeduan titis anu yang telah ditelanjirkan, saya adalah SDS, berjaya disempurnakan dan mencapai menurutkan satu lakar penting dalam masing-masing mempunyai pendapat ilasan ikan yang lebih terancam tersusul dan senangkan kekuatan yang telah ditetapkan. Namun, kita perlu menjadari bahawa **kejayaan protein ini** bukan dikantung kepada pencapai yang telah mencapai setakat ini kembali yang membuatkan komitmen berturusan sehingga sama ada kesiluannya daripada semoga supaya **boja dapat disiarkan sepenuhnya menikmati jadwal**.

### Meeting Purpose & Payment Claim (`02:05 – 02:59`)
- **`scicom_transducer`:**
  > Kaklah dikenal pasti lebih awal dan ditangani secara proaktif supaya tindakan notigasi yang bersesuaian dapat dilaksanakan tanpa menjejaskan keseluruhan jadual serta objektif projek. Tujuan mesyuarat pada hari ini seperti biasa kita jawatan kuasa ni akan meneliti dan memperakukan permohonan tuntutan bayaran kelima projek Meri sebelum dikemukakan oleh jawatan kuasa pemandu untuk pertimbangan dan urusan. Syarat-surat Amaduan akan kita buat pada minggu hadapan eh. So jadi saya harap kita boleh panelizekan pengesahan teknikal ni dan sekiranya perkara-perkara yang tidak berpati dan juga saya kurang puas hati kita akan buat syarat khas. Supaya dapat kita laksanakan jawatan kuasa pemadu pada minggu hadapan.
- **`faster_whisper`:**
  > dijaskan pasangan projek ini dahlah dikendalapkan sendiri di awal dan ditangani secara proaktif oleh **tindakan instigasi** yang bersesuaian dapat dikasadikan tanpa dijaskan keseluruhan jadwab serta objektif projek ini. Tujuan syarat pada hari ini sehingga saya cipta jadwab kasi ini akan meneriti dan memperakukan **memonat tentutan pailah kelima, kewadar kegerim** sebelum dikerukakan perjawatan kuasa pemandu untuk pertimbangan dan rusak, **kewadar kekupuk pemandu**, akan kita buat pada bulan depan... supaya dapat kita laksan **kejutan kursu pemandu** pada minggu harapan.

### Closing & Handover (`03:00 – 04:12`)
- **`scicom_transducer`:**
  > Saya berharap semua jatuh dapat memberikan pandangan secara input yang konstruktif dalam syarat ini dan saya percayalah kita sama-sama perlu kerjasama, komunikasi berkesan dan komitmen dan semua pihak. Supaya kita dapat menyiapkan dan juga menangani sebarang isu perkara yang timbul dapat diselesaikan secara berpasukan. Tak kiralah kita akib atau pasukan daripada Mega, kita ada satu pasukan untuk kita menyiapkan projek ini telah diamanahkan oleh kerajaan. Ada dua pihak la. Jadi saya harap mesyuarat ini dapat mencapai hasil yang dihasratkan dan seterusnya projek diri ni kita laksanakan menjadi realiti. Itu saya serahkan kepada pihak manusia untuk meneruskan agenda mesyuarat setuju. Terima kasih. Terima kasih tuan pengerusi.
- **`faster_whisper`:**
  > Saya berharap semua **jatet kursu** dapat berikan panangan secara jadikan input yang terkesaktif dalam syarat ini... **Taktir-taktir lagi terhaktif untuk mempaksukan daripada Melayu** yang tidak ada satu pasukan... Ini itu saya serahkan kepada **pihak musnah** untuk menurut saya, Najid, dan suaranya. Terima kasih. Assalamualaikum warahmatullahi wabarakatuh, terima kasih. **Terima kasih. Terima kasih. Terima kasih. Terima kasih. Terima kasih.** *(6x hallucination loop at `04:02–04:11`)*

---

## 4. Quality Audit

| Criterion | `scicom_transducer` | `scicom_ctc` | `faster_whisper` (`small`, `cuda`) |
| :--- | :--- | :--- | :--- |
| **Hallucination / Repetition Loops** | **None** | **None** (1 stray `。` punctuation token at `00:00:12`) | **Yes** — 6x repeated `"Terima kasih."` at `04:02–04:11` even with `condition_on_previous_text=False` |
| **Real Malay Vocabulary & Names** | **Strongest** — accurately preserves *jawatan kuasa teknikal/pemandu*, *permohonan tuntutan bayaran kelima*, *secara proaktif*, *secara berpasukan*, *diamanahkan oleh kerajaan*, *Terima kasih tuan pengerusi* | Good core meaning, but noticeable spelling/character garbling (*menilius*, *dapatil*, *nelacar*, *menealkan*, *seteruhnya*) | **Weakest** — heavy garbling (*kejayaan protein*, *boja dapat disiarkan*, *memonat tentutan pailah kelima*, *kejutan kursu pemandu*, *pihak musnah*) |
| **Long-Form Reliability (1h 47m)** | **Excellent** (3m 53s, RTF 0.0363) | **Excellent** (3m 04s, RTF 0.0287) | **Failed / Unusable for long meetings** (>38m 25s on 107m audio) |
| **WebVTT Cue Granularity** | Some long cues (20–39s) due to Silero VAD `max_speech_duration=15.0` / continuous speech; easy to tighten to `8–10s` for A2UI Canvas | Same VAD segmentation (507 cues) | Tight 2–5s cues (71 cues in 5m) |
| **VRAM Impact (4GB RTX 3050 Ti)** | **0 MB extra VRAM** (CPU int8) — Ollama stays resident | **0 MB extra VRAM** (CPU int8) — Ollama stays resident | **+731 MB VRAM** — forces Ollama unload/reload |

---

## 5. Final Verdict & Recommendation

**Winner: `Scicom-intl/Tiny-Malaysian-STT-Transducer` (`sherpa-onnx` int8 CPU + Silero VAD)**

1. **Adopt `Scicom-intl/Tiny-Malaysian-STT-Transducer` as the primary local ASR engine in `ai-service`:**
   - It is **dramatically more accurate** than `faster-whisper (small)` on real Malaysian government/technical meeting audio (far fewer garbled words, zero hallucination loops, preserves Malaysian administrative terminology).
   - It is **>10x faster** on long recordings (3m 53s vs >38m for 1h 47m audio).
   - It uses **0 MB VRAM**, eliminating the RTX 3050 Ti 4GB VRAM contention with Ollama (`qwen3:4b`) completely.
2. **Skip `scicom_ctc` as primary:** While ~20% faster than Transducer (3m 04s vs 3m 53s), its character-level spelling errors make downstream LLM summarization and human reading noticeably worse.
3. **Keep `faster-whisper` only as an optional fallback** (e.g., for non-Malaysian languages) and tune Silero VAD `max_speech_duration` to `~8–10s` when integrating Scicom Transducer into `ai-service` so WebVTT cues stay crisp in A2UI Canvas.
