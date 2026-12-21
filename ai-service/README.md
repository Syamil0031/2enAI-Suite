# PLAUD NOTE Clone — AI Microservice & Engine Minit Mesyuarat

Microservice pintar berasaskan **FastAPI**, **faster-whisper**, **Ollama (`qwen3:4b-instruct-2507-q4_K_M`)**, **ReportLab**, dan **python-docx** untuk memproses fail mesyuarat, mentranskrip audio/video secara *non-blocking*, menjalankan pascapemprosesan deterministik anti-halusinasi, serta menjana laporan **PDF Rasmi** dan **Word (`.docx`)** mengikut piawaian **SV / JPA / MAMPU Malaysia**.

---

## 🔄 Aliran Pemprosesan Microservice

```mermaid
flowchart TD
    REQ["Permintaan API / LibreChat Tool<br/>(Audio, Video, .vtt, .json, .txt)"] --> RESOLVE["1. Resolusi & Keselamatan Fail<br/>• Semakan path traversal (HTTP 403)<br/>• Depth-4 scan + LibreChat attachment boost"]
    RESOLVE --> PARSE{"Jenis Fail?"}
    PARSE -- "Audio / Video" --> WHISPER["2A. faster-whisper (_transcribe_sync)<br/>• asyncio.to_thread (non-blocking)<br/>• VAD filter + auto bahasa (ms/en)"]
    PARSE -- "VTT / JSON / TXT" --> VTT["2B. Parser Transkrip<br/>• Kekalkan giliran penutur<br/>• extract_explicit_speakers()"]
    WHISPER --> QG["3. validate_transcript_quality()<br/>• Panjang minimum &ge;15 perkataan<br/>• Pengesanan repetition loop &le;40%"]
    VTT --> QG
    QG --> LLM["4. Ollama qwen3:4b-instruct-2507-q4_K_M<br/>• SV_MINUTES_JSON_SCHEMA<br/>• temp=0.0, repeat_penalty=1.15, num_ctx=4096<br/>• repair_truncated_json() + Auto-Retry Seksyen 4"]
    LLM --> NORM["5. normalize_sv_minutes_pipeline()<br/>• Tajuk dedup & fallback pembukaan<br/>• Segmentasi topik kronologi (Seksyen 2)<br/>• Guard 'bersetuju' luar & larangan dasar (Seksyen 3)<br/>• Pisah ayat, lindungi pasif 'akan di...' & grounding tarikh (Seksyen 4)<br/>• Sapuan global &lt;PLACEHOLDER&gt;"]
    NORM --> EXPORT["6. Dwi-Eksport Dokumen<br/>• pdf_generator.py (ReportLab, thread-safe)<br/>• docx_generator.py (python-docx)"]
```

---

## 🌟 Ciri-Ciri Utama

1. **Sokongan Pelbagai Format Fail (Audio, Video & Transkrip):**
   * **Audio / Video:** `.m4a`, `.mp3`, `.wav`, `.mp4`, `.ogg`, `.webm`.
   * **Transkrip Sedia Ada:** `.vtt` (WebVTT daripada Teams/Zoom), `.json`, `.txt`.
2. **Transkripsi *Non-Blocking* (`faster-whisper`):**
   * Dijalankan melalui `asyncio.to_thread` (`_transcribe_sync`) supaya event loop FastAPI kekal responsif.
   * Dilengkapi penapis *Voice Activity Detection* (VAD) serta pengesanan automatik Bahasa Melayu (`ms`) dan Bahasa Inggeris (`en`).
3. **Ekstraksi Berstruktur (`Ollama qwen3:4b-instruct-2507-q4_K_M`):**
   * Dioptimumkan untuk GPU 4GB VRAM dengan `temperature: 0.0`, `repeat_penalty: 1.15`, `num_ctx: 4096`, dan `SV_MINUTES_JSON_SCHEMA`.
   * Dilengkapi `repair_truncated_json()` dan *focused Section 4 retry pass* (`validate_raw_action_items` -> `retry_extract_action_items_via_ollama`) jika berlaku kebocoran placeholder, kata kerja tunggal, atau duplikasi templat.
4. **Pipeline Pascapemprosesan Deterministik (`normalize_sv_minutes_pipeline()`):**
   * **100% *Topic-Agnostic*:** Tiada kata kunci domain atau nama khusus di-*hardcode*.
   * **Tajuk & Metadata:** Menyekat duplikasi kata (`MESYUARAT MESYUARAT`), *fallback* tajuk daripada pembukaan mesyuarat jika tajuk terlalu pendek, dan menyekat tarikh/zon masa/platform rekaan.
   * **Seksyen 2:** Segmentasi topik mengikut urutan kronologi, tajuk neutral, *quality gate* bagi output kosong/pendek, penghapusan *heading echo*, dan pembersihan ganti nama pihak ketiga tanpa `"Pihaknya"` tergantung.
   * **Seksyen 3:** Mengekalkan status *menunggu kelulusan*, menyekat positif palsu `"bersetuju"` entiti luar (`akaun/pelanggan yang bersetuju`), menangkap ketetapan larangan dasar (`supaya tidak ... tanpa kelulusan`, `tidak dibenarkan ... tanpa kelulusan`, `had maksimum ... tanpa kelulusan`) serta pengesahan `"Setuju."`, dan membetulkan penyongsangan perbandingan angka.
   * **Seksyen 4:** Pemisahan sempadan ayat (menyekat soalan peralihan topik), perlindungan ayat pasif `"akan di..."` (tidak terpotong kepada satu kata kerja), validator tugasan `>= 4` perkataan, penetapan pemilik sebenar (*named-assignee override*), keutamaan penggabungan delegasi aktif + tarikh spesifik, dan grounding tarikh akhir relatif (`minggu depan`, `minggu hadapan`, `bulan depan`, `esok`, `lusa`, `hujung minggu ini`, `akhir bulan`).
5. **Dwi-Eksport Piawaian SV / JPA / MAMPU:**
   * **PDF Rasmi (`pdf_generator.py`):** `make_numbered_canvas` terasing bagi setiap dokumen (*thread-safe*), `keepWithNext`/`KeepTogether`, penomboran hierarki, jadual tindakan 4 lajur, dan *running header/footer*.
   * **Word Boleh Diedit (`docx_generator.py`):** Fail `.docx` kemas sedia disunting oleh urus setia.
6. **Integrasi Penuh LibreChat (OpenAPI Action Tool):**
   * Menyediakan `/openapi.json` untuk didaftarkan terus sebagai *Custom Action*.
   * Resolusi fail selamat (sekatan *path traversal* HTTP 403, tiada *silent fallback* untuk nama fail tidak wujud) serta pengesanan fail terkini berdasarkan *timestamp* lampiran mesej LibreChat dan imbasan subdirektori *depth-4*.

---

## 📁 Struktur Fail

```text
ai-service/
├── main.py              # Kod teras FastAPI, Whisper, Ollama, normalize_sv_minutes_pipeline() & API Tools
├── canvas_a2ui.py       # Pengurusan job & permukaan A2UI Canvas (VTT cues <-> WEBVTT & Quick-Fill 5W1H)
├── drawio_mcp_server.py # Pelayan MCP Draw.io & Tesis (:8004, /mcp & GET /health)
├── static/
│   ├── a2ui-canvas.js      # Panel sisi interaktif A2UI Canvas (VTT, PDF Preview, Quick-Fill 5W1H, RAG+, AI Queue)
│   ├── governance-hub.js   # Admin & HOD Governance Hub & Template Vault (menggantikan legacy admin-panel)
│   └── template-picker.js  # Bar pemilih templat kompak Agent 3 (Jinja2 + KRISA MCP D01-D18)
├── pdf_generator.py     # Modul penjana PDF JPA/MAMPU dengan ReportLab (thread-safe)
├── docx_generator.py    # Modul penjana Word (.docx) dengan python-docx
├── requirements.txt     # Senarai pakej Python
├── .env                 # Konfigurasi persekitaran aktif
├── .env.example         # Templat contoh konfigurasi
├── start.bat            # Pelancar 1-klik untuk Windows Command Prompt
├── start.ps1            # Pelancar untuk Windows PowerShell
├── test_service.py      # Skrip ujian kesihatan pelayan
├── generated_pdfs/      # Folder simpanan fail PDF yang telah dijana
└── generated_docs/      # Folder simpanan fail Word (.docx) yang telah dijana
```

---

## ⚙️ Keperluan Sistem

- **Sistem Operasi:** Windows 10 / 11 (64-bit)
- **Python:** Versi 3.10 atau lebih baharu
- **Ollama:** [ollama.com](https://ollama.com) dengan model `qwen3:4b-instruct-2507-q4_K_M`:
  ```bash
  ollama pull qwen3:4b-instruct-2507-q4_K_M
  ```
- **GPU (Disyorkan):** NVIDIA GPU dengan 4GB+ VRAM (CUDA) atau CPU (`int8`).

---

## 🚀 Cara Menjalankan Pelayan

### Kaedah 1: Skrip 1-Klik (Disyorkan)
Klik dua kali **`start.bat`** (atau jalankan **`start.ps1`**). Pelayan akan aktif di `http://localhost:8000`.

### Kaedah 2: Manual melalui PowerShell
```powershell
cd ai-service
python -m venv venv
.\venv\Scripts\Activate.ps1
pip install -r requirements.txt
uvicorn main:app --host 0.0.0.0 --port 8000 --reload
```

---

## 🔗 Dokumentasi & Endpoint API

* **Interactive Swagger UI:** [http://localhost:8000/docs](http://localhost:8000/docs)
* **OpenAPI Schema:** [http://localhost:8000/openapi.json](http://localhost:8000/openapi.json)
* **Status Kesihatan:** [http://localhost:8000/health](http://localhost:8000/health)

| Kaedah | Laluan | Penerangan |
| :--- | :--- | :--- |
| `POST` | `/api/v1/tools/process-meeting` | **Tool Utama LibreChat:** Mentranskrip/membaca fail, menjana minit berstruktur, membina fail PDF & Word SV, dan memulangkan pautan muat turun. |
| `GET` | `/api/v1/tools/list-meetings` | Menyenaraikan fail mesyuarat terkini yang tersedia dalam storan muat naik. |
| `POST` | `/api/v1/tools/generate-pdf` | Menjana fail PDF terus daripada data JSON ringkasan mesyuarat. |
| `POST` | `/api/v1/tools/generate-docx` | Menjana fail Word (`.docx`) terus daripada data JSON ringkasan mesyuarat. |
| `GET` | `/api/v1/pdf/{filename}` | Memuat turun atau pratonton fail PDF yang telah dijana. |
| `GET` | `/api/v1/docx/{filename}` | Memuat turun fail Word (`.docx`) yang telah dijana. |
| `GET` | `/api/v1/vtt/{filename}` | Memuat turun fail WebVTT (`.vtt`) yang telah dijana atau disunting. |
| `GET` | `/api/v1/canvas/{job_id}/surface` | Memuatkan data permukaan A2UI Canvas (audio, segmen VTT, dan metadata). |
| `POST` | `/api/v1/canvas/{job_id}/action` | Menyimpan suntingan VTT ke Nextcloud (`save_vtt_nextcloud`) atau tindakan Canvas lain. |
| `POST` | `/api/v1/process-audio` | Mentranskrip fail audio/video yang dimuat naik terus (*multipart/form-data*). |
| `POST` | `/api/v1/summarize-text` | Meringkaskan teks transkrip kepada format minit mesyuarat berstruktur. |
| `GET` | `/health` | Pemeriksaan status kesihatan pelayan, Whisper, dan Ollama. |

---

## ✅ Menjalankan Suite Ujian

Dari direktori utama projek:
```powershell
.\ai-service\venv\Scripts\python.exe -m py_compile ai-service/main.py ai-service/pdf_generator.py ai-service/docx_generator.py
.\ai-service\venv\Scripts\python.exe -m unittest discover -s . -p "test_*.py" -v
```
Semua **39 ujian automatik** (`test_production_verification.py` & `test_adversarial_domains.py`) mengesahkan sifar *overfitting*, grounding ketat, keselamatan *path traversal*, *thread safety* PDF, dan integriti semua 5 seksyen minit.

---

## 🤖 Integrasi Bersama LibreChat

1. **Konfigurasi `librechat.yaml`:**
   ```yaml
   actions:
     allowedDomains:
       - "host.docker.internal"
       - "127.0.0.1"
       - "localhost"
     allowedAddresses:
       - "host.docker.internal:8000"

   fileConfig:
     defaultLLMDeliveryPath:
       overrides:
         "audio/*": "none"
         "video/*": "none"
         "text/*": "none"
   ```
2. **Daftar Action Dalam LibreChat:**
   * Buka **Agent Settings** -> **Actions** -> **Add Action**.
   * Masukkan Schema URL: `http://host.docker.internal:8000/openapi.json` dengan Authentication **None**, kemudian klik **Create**.

---

## 🛠️ Penyelesaian Masalah (Troubleshooting)

* **Ralat 400 Multimodal daripada Ollama:** Pastikan `defaultLLMDeliveryPath` ditetapkan kepada `"audio/*": "none"` dalam `librechat.yaml` supaya fail audio tidak dihantar sebagai *binary prompt* kepada Qwen.
* **Ralat "Error processing file" semasa muat naik audio di LibreChat:** Pastikan patch `allowUnknownMessageConsumer: messageAttachment` diikat ke `/app/api/server/services/Files/process.js` dalam `docker-compose.override.yaml`.
* **Kelajuan LLM Perlahan:** Gunakan `OLLAMA_MODEL=qwen3:4b-instruct-2507-q4_K_M` (muat 100% dalam 4GB VRAM GPU berbanding model 7B yang mengalami *CPU offloading*).
