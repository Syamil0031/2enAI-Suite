# PLAUD NOTE Clone — `rust-anything` Edition (Hybrid Python + Rust PyO3)

> [!IMPORTANT]
> Ini ialah **salinan projek versi [`rust-anything`](https://github.com/erkamyaman/rust-anything)** daripada projek asal `AI Minute Meeting pdf` (projek asal tidak disentuh).
> Modul deterministik teras (**6 modul, 51 fungsi**) dalam `ai-service/` telah diport ke Rust (`#![forbid(unsafe_code)]`) melalui jambatan PyO3, dibuktikan **15,259 / 15,259 kes sepadan (100%, 0% fallback)** dengan `rust-anything diff` & `rust-anything gate` (12/12 lulus pada kesemua 6 crate), dan disahkan dengan **48 / 48 ujian automatik** (`RUST_ANYTHING_MODE=new` & `old`).
>
> **Kawalan pantas (`rust-anything-env.ps1`):**
> ```powershell
> . .\rust-anything-env.ps1
> rust-anything diff   .\ai-service\rust\minutes-core-rs
> rust-anything bench  .\ai-service\rust\minutes-core-rs
> rust-anything gate   .\ai-service\rust\minutes-core-rs
> rust-anything disable .\ai-service\rust\minutes-core-rs   # kembali ke Python 100%
> rust-anything enable  .\ai-service\rust\minutes-core-rs   # aktifkan semula Rust
> ```
> Pelan gelombang migrasi & ADR: [ai-service/rust/MAP.md](ai-service/rust/MAP.md) · [ai-service/rust/DECISIONS.md](ai-service/rust/DECISIONS.md) · [ai-service/rust/GLOSSARY.md](ai-service/rust/GLOSSARY.md)

---

Sistem klon PLAUD NOTE **100% *self-hosted* dan *offline-first*** untuk pemprosesan rakaman audio/video serta transkrip mesyuarat (Bahasa Melayu & Bahasa Inggeris), analisis kandungan berasaskan AI tempatan (**Ollama `qwen3:4b-instruct-2507-q4_K_M`**), lapisan pascapemprosesan deterministik anti-halusinasi, dan penjanaan minit mesyuarat rasmi piawaian **SV / JPA / MAMPU Malaysia** dalam dwi-format **PDF Rasmi** dan **Microsoft Word (`.docx`)**.

---

## 🎯 Gambaran Keseluruhan Sistem & Kes Penggunaan (5W1H)

| Dimensi | Penerangan |
| :--- | :--- |
| **What (Apa)** | Pembantu Minit Mesyuarat AI tempatan yang menukar rakaman audio/video atau transkrip `.vtt` menjadi minit mesyuarat rasmi Bahasa Melayu piawaian DBP/SV dalam format **PDF** dan **DOCX** dengan tindakan susulan berstruktur **5W1H**. |
| **Who (Siapa)** | Urus setia mesyuarat, pengurus projek, pegawai sektor awam, dan pasukan korporat yang memerlukan draf minit tepat tanpa mendedahkan data sulit kepada awan pihak ketiga. |
| **Why (Mengapa)** | Menghapuskan halusinasi LLM (angka rekaan, tarikh akhir palsu, tugasan lampau) sambil mengekalkan **100% privasi luar talian** pada perkakasan GPU 4GB VRAM yang jimat kos. |
| **Where (Di Mana)** | Berjalan sepenuhnya pada mesin tempatan (`127.0.0.1` / `localhost` / `::1`) — FastAPI (`:8000`), Ollama (`:11434`), LibreChat UI, dan UniServerZ PHP/MySQL. |
| **When (Bila)** | Dijalankan atas permintaan sebaik sahaja fail `.vtt` atau rakaman audio/video dimuat naik; model ASR dan LLM bertukar milik VRAM secara dinamik mengikut fasa kerja. |
| **How (Bagaimana)** | Pengindeksan baris `[L001]` -> 3 panggilan Ollama berjujukan (*KV-cache optimized*) -> pengesahan deterministik `grounding.py` (petikan verbatim, angka, tarikh akhir, 5W1H) -> `normalize_sv_minutes_pipeline` -> eksport PDF & DOCX. |

---

## 🔄 1. Aliran Pipeline End-to-End (Gambaran Keseluruhan)

Sistem memproses input audio, video, atau transkrip sehingga menghasilkan dokumen minit mesyuarat rasmi melalui **8 fasa automatik**:

```mermaid
flowchart TD
    A["1. Input Fail Mesyuarat<br/>• Audio/Video: .mp3, .wav, .m4a, .mp4, .ogg, .webm<br/>• Transkrip: .vtt (WebVTT), .json, .txt<br/>• Resolusi Fail Selamat & Semakan Path Traversal"] --> B{"Jenis Input?"}

    B -- "Audio / Video" --> C["2A. Transkripsi Tempatan (faster-whisper)<br/>• Lazy-load + Ollama keep_alive:0 handoff<br/>• Penapis VAD & auto-kesan BM/BI + Timestamp<br/>• Auto-unload CUDA cache (finally:) sebelum LLM"]
    B -- "Transkrip (.vtt / .json / .txt)" --> D["2B. Parser & Indeks Baris Deterministik<br/>• Sifar beban GPU PyTorch/ASR untuk fail .vtt<br/>• Indeks setiap giliran: [L001], [L002], ...<br/>• Ekstrak penutur & segmentasi topik kronologi"]

    C --> E["3. Quality Gate Transkrip<br/>• Semak panjang minimum (&ge;15 perkataan)<br/>• Kesan gelung pengulangan/halusinasi Whisper (&le;40%)"]
    D --> E

    E --> F["4. 3 Panggilan Ollama Berjujukan (KV-Cache Optimized)<br/>• Prefix sistem & transkrip [L001] sama pada semua panggilan<br/>• Panggilan 1: Tajuk, Metadata, Seksyen 1, 2 & Penutup<br/>• Panggilan 2: Seksyen 3 (keputusan + line_id + quote)<br/>• Panggilan 3: Seksyen 4 (5W1H + line_id + quote — langkau jika sesi tanpa tindakan)"]

    F --> G["5. Pengesahan Deterministik (grounding.py)<br/>• Sahkan line_id & petikan verbatim (&ge;0.85 fallback)<br/>• Tolak angka halusinasi, kerja lampau & soalan terjawab<br/>• Sahkan 5W1H (where/how/why) & tarikh akhir"]

    G --> H["6. Pascapemprosesan DBP/SV (normalize_sv_minutes_pipeline)<br/>• Buang awalan prompt bocor & fokus generik<br/>• Gabung ayat 5W1H ke jadual 4 lajur + nota Semakan 5W1H"]

    H --> I["7. Penjanaan Dokumen Dwi-Format (Thread-Safe)<br/>• ReportLab (pdf_generator.py) &rarr; PDF Rasmi<br/>• python-docx (docx_generator.py) &rarr; Word (.docx) Boleh Diedit"]

    I --> J["8. Hasil & Edaran<br/>• Ringkasan Markdown dalam LibreChat / UI<br/>• Pautan Muat Turun PDF & Word (.docx)"]
```

---

## 🧠 2. Aliran Terperinci Pipeline Pascapemprosesan (`normalize_sv_minutes_pipeline`)

Bagi memastikan output model 3B setempat sentiasa tepat, bebas halusinasi, dan mematuhi format korporat Malaysia tanpa *hardcoding* domain, setiap JSON output LLM melalui **7 lapisan pengesahan deterministik**:

```mermaid
flowchart LR
    IN["JSON Mentah LLM<br/>+ Transkrip Asal"] --> S1["1. Tajuk & Grounding<br/>• Buang duplikasi kata<br/>  (elak MESYUARAT MESYUARAT)<br/>• Fallback tujuan pembukaan<br/>  jika tajuk terlalu pendek"]

    S1 --> S2["2. Metadata & Seksyen 1<br/>• Sekat tahun/zon masa/platform palsu<br/>• Kehadiran tepat daripada penutur<br/>• Ucapan Pengerusi wacana ketiga"]

    S2 --> S3["3. Seksyen 2 (Perkara Dibincangkan)<br/>• Segmentasi topik ikut kronologi<br/>• Tajuk neutral tanpa bias arah<br/>• Quality Gate gantikan stub kosong<br/>• Pembersihan ganti nama (tiada 'Pihaknya' tergantung)"]

    S3 --> S4["4. Seksyen 3 (Keputusan & Dasar)<br/>• Kekalkan status menunggu kelulusan<br/>• Kecualikan 'bersetuju' pihak luar<br/>• Tangkap larangan dasar & 'Setuju.'<br/>• Betulkan penyongsangan perbandingan angka"]

    S4 --> S5["5. Seksyen 4 (Tindakan Susulan)<br/>• Pisah sempadan ayat (buang soalan peralihan)<br/>• Lindungi ayat pasif 'akan di...'<br/>• Validasi tugasan (&ge;4 perkataan)<br/>• Override pemilik tugasan & gabung delegasi+pengesahan<br/>• Grounding tarikh akhir relatif (minggu depan, lusa, dll.)"]

    S5 --> S6["6. Seksyen 5 & Global Sweep<br/>• Penutup rasmi berasaskan transkrip<br/>• Sapuan global &lt;PLACEHOLDER&gt;<br/>• Semakan akhir setiap medan"]

    S6 --> OUT["SVMeetingMinutes<br/>Sedia untuk PDF & DOCX"]
```

---

## 🏗️ 3. Seni Bina Sistem (System Architecture)

```mermaid
graph TD
    User["Pengguna / Urus Setia"] -->|Web / Chat UI| ClientUI["LibreChat Agent UI / PWA Frontend"]
    ClientUI -->|REST API / OpenAPI Tool| FastAPI["FastAPI AI Microservice (:8000)"]

    subgraph AI_Engine ["ai-service/ (Python 3.10+)"]
        FastAPI -->|Speech-to-Text| Whisper["faster-whisper (CUDA GPU / CPU int8)"]
        FastAPI -->|Structured Extraction| Ollama["Ollama Local LLM (qwen3:4b-instruct-2507-q4_K_M)"]
        FastAPI -->|Post-Processing| Pipeline["normalize_sv_minutes_pipeline()"]
        Pipeline -->|PDF Export| ReportLab["ReportLab (Thread-Safe NumberedCanvas)"]
        Pipeline -->|DOCX Export| DocxEngine["python-docx Engine"]
    end

    subgraph Storage_Stack ["backend/ & LibreChat Storage"]
        FastAPI -.->|Resolusi Fail Terkini| Uploads["LibreChat Uploads (Depth-4 + Attachment Boost)"]
        ClientUI -.->|Rekod & Arkib| PHPBackend["PHP REST API (UniServerZ / MySQL)"]
    end

    ReportLab -->|Muat Turun PDF| ClientUI
    DocxEngine -->|Muat Turun .docx| ClientUI
```

### Komponen Utama
1. **AI Microservice (`ai-service/`):** Dibina dengan **FastAPI**, **faster-whisper**, **Ollama (`qwen3:4b-instruct-2507-q4_K_M`)**, **ReportLab**, dan **python-docx**. Menguruskan transkripsi *non-blocking*, ekstraksi JSON berstruktur, pascapemprosesan deterministik, serta penjanaan PDF & Word.
2. **Integrasi LibreChat Agent:** Dikonfigurasikan sebagai *OpenAPI Action Tool* (`http://localhost:8000/openapi.json`) dengan sokongan pengesanan fail terkini secara pintar (mengambil kira masa lampiran mesej LibreChat & imbasan subdirektori).
3. **Backend PHP & PWA (`backend/`):** API PHP di atas UniServerZ (Apache/MySQL) untuk penyimpanan rekod mesyuarat, status tindakan susulan, dan arkib tempatan.

---

## 🌟 4. Ciri-Ciri Utama & Jaminan Kualiti

1. **100% Privasi & Luar Talian (*Offline-First*):** Tiada audio, transkrip, atau dokumen mesyuarat dihantar ke pelayan awan pihak ketiga. Sesuai untuk mesyuarat pengurusan, kewangan, perundangan, dan sektor awam.
2. **100% *Topic-Agnostic* (Sifar *Overfitting*):** Semua peraturan pascapemprosesan berasaskan struktur tatabahasa Melayu/Inggeris dan format minit rasmi — tiada kata kunci domain, nama individu, atau angka syarikat yang di-*hardcode*.
3. **Kawalan Anti-Halusinasi Menyeluruh:**
   * **Tajuk & Metadata:** Mengelakkan duplikasi awalan tajuk (`MESYUARAT MESYUARAT`), menyekat tarikh/tahun/zon masa (`WIB`, dll.) serta platform maya palsu (`Zoom`/`Google Meet`/`WebVTT`), dan menjana tajuk deskriptif daripada pembukaan mesyuarat apabila tajuk LLM terlalu pendek.
   * **Perkara Dibincangkan (Seksyen 2):** Segmentasi topik mengikut kronologi sebenar, pembetulan tajuk neutral, penghapusan pengulangan tajuk (*heading echo*), penyekatan kebocoran tugasan/penutup, dan penukaran gaya bahasa rasmi pihak ketiga tanpa ganti nama tergantung (`Pihaknya`).
   * **Keputusan Mesyuarat (Seksyen 3):** Mengekalkan perbezaan antara perkara *menunggu kelulusan* berbanding *diluluskan*, mengecualikan ayat status pihak luar (`akaun/pelanggan yang bersetuju`), menangkap ketetapan larangan dasar (`supaya tidak ... tanpa kelulusan`, `tidak dibenarkan ... tanpa kelulusan`, `had maksimum ... tanpa kelulusan`) serta pengesahan pengerusi (`Setuju.`), dan membetulkan penyongsangan perbandingan angka (`ke bawah` vs `melebihi`).
   * **Tindakan Susulan (Seksyen 4):** Pemisahan sempadan ayat (menyekat soalan peralihan topik daripada bocor ke sel tugasan), perlindungan ayat pasif (`akan dikongsikan`/`akan dihantar` tidak dipotong menjadi satu perkataan), validator tugasan minimum 4 perkataan, penetapan pemilik tugasan sebenar (*named-assignee delegation override*), penggabungan delegasi + pengesahan yang mengutamakan frasa aktif lengkap dengan tarikh sasaran paling spesifik, serta penangkapan tarikh akhir relatif (`minggu depan`, `minggu hadapan`, `bulan depan`, `esok`, `lusa`, `hujung minggu ini`, `akhir bulan`).
4. **Dwi-Eksport Piawaian SV / JPA / MAMPU:**
   * **PDF Rasmi (`ReportLab`):** *Thread-safe* (`make_numbered_canvas`), header/footer muka surat dinamik, penomboran hierarki (`1.1`, `2.1.1`, `3.1`), jadual tindakan susulan 4 lajur, serta `keepWithNext`/`KeepTogether`.
   * **Word (`.docx`) (`python-docx`):** Boleh disunting terus oleh urus setia sebelum edaran rasmi.

### Pengoptimuman GPU 4GB VRAM (RTX 3050 + `qwen3:4b`)
* **Sifar Pramuatan GPU Semasa Melahu:** Kedua-dua `ai-service/main.py` dan `services/asr-tools/python/persistent_worker.py` menggunakan *strict lazy-loading* untuk model Whisper (`turbo` / `small`). Muat naik fail `.vtt` menggunakan **0 MiB VRAM** PyTorch/ASR.
* **Serah Terima VRAM Ketat (ASR ↔ Ollama):**
  1. Sebelum Whisper dimuatkan pada CUDA untuk fail audio, sistem menghantar permintaan nyahmuat Ollama (`POST /api/generate` dengan `"keep_alive": 0`).
  2. Sebaik sahaja transkripsi selesai (dalam blok `finally:`), model Whisper dinyahmuat serta-merta (`del model`, `gc.collect()`, `torch.cuda.empty_cache()`) supaya keseluruhan ~4GB VRAM bebas sebelum `generate_meeting_minutes_via_ollama()`.
* **Tetapan Persekitaran Disyorkan (4GB VRAM):**
  ```powershell
  # Wajib untuk RTX 3050 4GB supaya qwen3:4b-instruct-2507-q4_K_M berjalan pada 100% GPU (bukan CPU)
  $env:OLLAMA_NUM_PARALLEL = "1"
  $env:OLLAMA_CONTEXT_LENGTH = "4096"
  $env:OLLAMA_FLASH_ATTENTION = "1"
  $env:OLLAMA_KV_CACHE_TYPE = "q4_0"
  ```
* **Kelajuan Sebenar (100% GPU pada RTX 3050):** ~**20s – 90s** setiap mesyuarat (peningkatan **8.6× – 11.0×** berbanding pelaksanaan CPU).

### Anti-Halusinasi, Tindakan 5W1H Ketat & Keselamatan Loopback
* **Grounding Petikan Berindeks (`ai-service/grounding.py`):** Setiap keputusan (Seksyen 3) dan tindakan susulan (Seksyen 4) wajib menyertakan `line_id` (`[L001]`, ...) dan `quote` verbatim. Item ditolak secara deterministik jika `line_id` tidak wujud, petikan tidak sepadan (fallback bertindih token `>= 0.85`), mengandungi angka halusinasi, merujuk kerja lampau yang sudah selesai (`sudah menukar`, `telah disiapkan`), atau soalan yang sudah dijawab.
* **Tindakan Susulan 5W1H:** Skema `SEC4_JSON_SCHEMA` mengekstrak medan teras (`who`, `what`, `when`) dan medan konteks pilihan (`where`, `how`, `why`) yang disahkan terhadap baris dipetik serta ±1 baris bersebelahan penutur sama — medan pilihan tidak berasas dikosongkan (`""`) tanpa menggugurkan tindakan sah, dan digabungkan menjadi satu ayat formal Bahasa Melayu dalam jadual 4 lajur sedia ada.
* **Peringatan Automatik `Semakan 5W1H`:** Jika mana-mana tindakan mempunyai `"Tidak dinyatakan"` bagi pemilik (`who`) atau tarikh sasaran (`when`), sistem menambah peringatan automatik di bahagian `PERKARA UNTUK PENGESAHAN SEBELUM EDARAN RASMI` menyenaraikan nombor `Bil.` berkaitan.
* **Penguatkuasaan Host Loopback-Sahaja:** `validate_ollama_host()` hanya membenarkan `OLLAMA_HOST` / `OLLAMA_BASE_URL` pada alamat *loopback* (`127.0.0.1`, `localhost`, `::1`) bagi menghalang kebocoran data mesyuarat secara tidak sengaja, melainkan diatasi secara eksplisit melalui `OLLAMA_ALLOW_NON_LOOPBACK=true`.

---

## 📁 5. Struktur Direktori

```text
AI Minute Meeting pdf/
├── ai-service/                        # Pelayan mikro AI (FastAPI, Whisper, Ollama, PDF & DOCX)
│   ├── main.py                        # API teras, skema JSON 5W1H, 3-panggilan Ollama & normalize_sv_minutes_pipeline()
│   ├── grounding.py                   # Indeks baris [L001], pengesahan petikan/angka/tarikh/5W1H & sekatan loopback
│   ├── minutes_core.py                # Utiliti deterministik teras (disokong jambatan Rust PyO3)
│   ├── canvas_a2ui.py                 # Pengurusan job & permukaan A2UI Canvas (VTT <-> JSON cues)
│   ├── static/a2ui-canvas.js          # Panel sisi interaktif A2UI Canvas untuk LibreChat (semak/edit/muat turun VTT)
│   ├── pdf_generator.py               # Penjana PDF rasmi piawaian SV (ReportLab, thread-safe)
│   ├── docx_generator.py              # Penjana dokumen Word (.docx) boleh disunting (python-docx)
│   ├── requirements.txt               # Senarai kebergantungan Python
│   ├── .env.example                   # Templat konfigurasi persekitaran
│   ├── start.bat / start_rust.bat     # Pelancar pantas AI Microservice
│   ├── generated_pdfs/                # Output fail PDF yang dijana
│   └── generated_docs/                # Output fail Word (.docx) yang dijana
├── backend/                           # Pelayan API PHP (UniServerZ / Apache / MySQL)
│   ├── api/                           # Endpoint REST API PHP (upload, meetings, meeting_detail, update_action_item, health)
│   ├── config/                        # Konfigurasi PDO MySQL & CORS
│   ├── services/                      # AIServiceClient, VttParser & JsonTranscriptParser
│   └── database/                      # Skrip skema pangkalan data MySQL
├── test_production_verification.py    # 62 ujian unit & integrasi produksi (grounding 5W1H, anti-halusinasi, keselamatan, API)
├── test_adversarial_domains.py        # 4 ujian domain tidak pernah dilihat (Akademik, Perundangan, Standup, DevOps Manglish)
├── Jalankan_PLAUD.bat / _RUST.bat     # Master Fast Launcher (AI Microservice + LibreChat)
└── README.md                          # Dokumentasi utama projek
```

---

## ⚡ 6. Permulaan Pantas (Quick Start)

### Keperluan Sistem
* **OS:** Windows 10 / 11 (64-bit)
* **Python:** 3.10+ (persekitaran maya tersedia di `ai-service/venv`)
* **Ollama:** Pastikan model `qwen3:4b-instruct-2507-q4_K_M` telah dipasang:
  ```bash
  ollama pull qwen3:4b-instruct-2507-q4_K_M
  ```
* **GPU (Disyorkan):** NVIDIA GPU 4GB+ VRAM (CUDA) untuk kelajuan penuh, atau CPU (`int8`).

### Menjalankan AI Microservice
1. Klik dua kali `ai-service/start.bat` (atau jalankan `Jalankan_PLAUD.bat` untuk pelancaran penuh bersama LibreChat).
2. Akses perkhidmatan di:
   * **API Base:** `http://localhost:8000`
   * **Swagger UI:** `http://localhost:8000/docs`
   * **OpenAPI Schema:** `http://localhost:8000/openapi.json`
   * **Health Check:** `http://localhost:8000/health`

---

## 🔌 7. Rujukan Endpoint REST API Utama

| Kaedah | Laluan Endpoint | Penerangan Ringkas |
| :--- | :--- | :--- |
| `POST` | `/api/v1/tools/process-meeting` | **Tool Utama LibreChat:** Memproses fail audio/video/transkrip, menjana minit berstruktur, serta mengeksport fail PDF & Word. |
| `GET` | `/api/v1/tools/list-meetings` | Menyenaraikan fail mesyuarat terkini yang dimuat naik mengikut susunan tarikh/lampiran terbaru. |
| `POST` | `/api/v1/tools/generate-pdf` | Menjana fail PDF terus daripada struktur data minit JSON. |
| `POST` | `/api/v1/tools/generate-docx` | Menjana fail Word (`.docx`) terus daripada struktur data minit JSON. |
| `GET` | `/api/v1/pdf/{filename}` | Memuat turun / pratonton fail PDF yang telah dijana. |
| `GET` | `/api/v1/docx/{filename}` | Memuat turun fail Word (`.docx`) yang telah dijana. |
| `GET` | `/api/v1/vtt/{filename}` | Memuat turun fail WebVTT (`.vtt`) yang telah dijana/disunting. |
| `GET` | `/api/v1/canvas/{job_id}/surface` | Memuatkan permukaan A2UI Canvas (audio, senarai segmen VTT, dan metadata job). |
| `POST` | `/api/v1/canvas/{job_id}/action` | Menyimpan suntingan VTT ke Nextcloud (`save_vtt_nextcloud`) atau tindakan Canvas lain. |
| `POST` | `/api/v1/process-audio` | Muat naik terus (*multipart/form-data*) audio untuk transkripsi & ringkasan. |
| `POST` | `/api/v1/summarize-text` | Menjana minit berstruktur terus daripada teks transkrip sedia ada. |
| `GET` | `/health` | Semakan status kesihatan Whisper, Ollama, dan penjana dokumen. |

---

## 📑 8. Struktur Dokumen Minit Piawaian SV (JPA / MAMPU)

* **Kepala Surat & Running Header:** `<TAJUK MESYUARAT> | DRAF MINIT`
* **Jadual Metadata:** Tarikh / Masa, Tempat / Platform, Pengerusi / Kehadiran, Fokus Mesyuarat
* **Asas Penyediaan:** Nota semakan ketepatan berasaskan transkrip rakaman
* **1. Ucapan Pengerusi dan Tujuan Mesyuarat:** Penomboran `1.1`, `1.2` (wacana ketiga rasmi)
* **2. Perkara-Perkara Dibincangkan:** Topik kronologi `2.1`, `2.2` dengan perincian fakta `2.1.1`, `2.1.2`
* **3. Status Keputusan dan Perakuan Mesyuarat:** Ketetapan dasar, sasaran, dan persetujuan `3.1`, `3.2`
* **4. Tindakan Susulan:** Jadual rasmi 4 lajur (`Bil.`, `Tindakan / Perkara`, `Pihak berkaitan*`, `Sasaran / Status`)
* **5. Penutup & Catatan Pengesahan Sebelum Edaran**
* **Running Footer:** `Draf berdasarkan transkrip • Muka surat X`

---

## ✅ 9. Pengujian & Pengesahan Kualiti (Automated Verification)

Projek ini dilengkapi suite ujian automatik merangkumi **66 ujian unit, integrasi & adversarial (66/66 lulus)** (`test_production_verification.py` = 62 ujian + `test_adversarial_domains.py` = 4 ujian):

```powershell
# Semakan sintaks Python
.\ai-service\venv\Scripts\python.exe -m py_compile ai-service/main.py ai-service/grounding.py ai-service/minutes_core.py ai-service/pdf_generator.py ai-service/docx_generator.py

# Jalankan keseluruhan 66 ujian automatik
.\ai-service\venv\Scripts\python.exe test_production_verification.py
.\ai-service\venv\Scripts\python.exe test_adversarial_domains.py
```

### Skop Ujian Yang Disahkan (66/66 Lulus)
* **Grounding Petikan & 5W1H (Inspirasi Tacet):** Ujian suntikan halusinasi mengesahkan penolakan 100% keputusan rekaan, tindakan palsu yang memetik `line_id` sebenar, angka halusinasi (cth. `2GB`), tarikh akhir palsu, kerja lampau (`sudah menukar`), soalan terjawab, serta pelucutan medan pilihan 5W1H (`where`/`how`/`why`) yang tidak berasas dan penjanaan nota `Semakan 5W1H`.
* **Keselamatan Host & 4GB VRAM:** Ujian penguatkuasaan `OLLAMA_HOST` loopback-sahaja, had `num_ctx` selamat 4GB VRAM, dan *lazy-loading* Whisper tanpa membebankan GPU untuk fail `.vtt`.
* **Sifar *Benchmark Overfitting*:** Imbasan kod sumber memastikan tiada kata kunci/nama khusus domain di-*hardcode* serta ujian adversarial merentas 4 domain baharu (Akademik, Perundangan, Standup Harian, DevOps Manglish).
* **Grounding & Anti-Halusinasi:** Penyekatan tarikh/zon masa/platform/peserta palsu, sapuan global `<PLACEHOLDER>`, pembetulan penyongsangan perbandingan angka (`ke bawah` vs `melebihi`), dan pemeliharaan status *menunggu kelulusan*.
* **Ketepatan Tajuk, Seksyen 2, 3 & 4:** Pencegahan tajuk berulang (`MESYUARAT MESYUARAT`) + *fallback* tujuan pembukaan, segmentasi topik kronologi, pengecualian `"bersetuju"` pihak luar, penangkapan larangan dasar + `"Setuju."`, penghapusan `"Pihaknya"` tergantung, pemisahan ayat berbilang + tarikh akhir relatif (`minggu depan`, `lusa`, `akhir bulan`), serta perlindungan ayat pasif (`akan dikongsikan`) + keutamaan penggabungan delegasi aktif.
* **Keselamatan & Konkurensi:** Sekatan *path traversal* (HTTP 403), pengasingan `NumberedCanvas` ReportLab (*thread-safe*), pembaikan JSON terpotong, transkripsi Whisper *non-blocking*, dan kontrak penuh endpoint FastAPI.

---

## 📝 10. Rekod Kemas Kini Terkini (v2.3)

### v2.3 — A2UI Interactive Canvas (VTT-Only Review & Timestamp Editor)
* **Pemain Audio Dipin (`Audio Rakaman Asal`):** Pemain `<audio>` gelap dan padat dipin terus di bawah header tetap (`flex-shrink: 0`) supaya kekal kelihatan semasa menatal senarai segmen VTT.
* **Kawalan Main Balik Berasingan (Mula & Tamat):**
  * **Butang Mula (`▶ HH:MM:SS.ss`):** Main balik berterusan dari `cue.start`.
  * **Butang Tamat (`HH:MM:SS.ss ⏹`):** Main 1.5 saat terakhir (`Math.max(start, end - 1.5)`) dan berhenti automatik tepat di `cue.end` melalui satu pembolehubah `previewStopAt` (tiada *listener* bertindih).
* **Pelarasan Mikro `±0.5s` & Pratonton Automatik:** Butang `-` / `+` untuk kedua-dua masa mula dan tamat dengan kemas kini DOM setempat (*in-place*, tiada lompatan skrol), pembundaran 2 titik perpuluhan, serta had sempadan ketat (`0 <= start <= end - 0.1`, `end <= audio.duration`).
* **Editor Cap Masa Sebaris (`⋮`):** Menu 2 langkah sebaris (*inline*, sifar pop-up/modal) di bawah baris cap masa (`✎ Masa Mula`, `✎ Masa Tamat`) yang menerima format `HH:MM:SS.ss`, `MM:SS.ss`, atau saat mentah dengan sokongan kekunci `Enter` / `Escape`.
* **Mod VTT-Sahaja & Muat Turun Terus:** Bar tindakan bawah untuk Audio-to-VTT kini memaparkan **`Simpan ke Nextcloud`** (dengan status `"Menyimpan..."` dan kekal pada paparan VTT) serta **`Muat Turun VTT`** yang menjana fail `WEBVTT` terus di sisi klien sepadan 100% dengan format Nextcloud (sambil mengekalkan mod Minit/PDF untuk ejen `Meeting to PDF`).

### v2.2 — Penambahbaikan Ketepatan Minit & Ujian Produksi

* **Tajuk & Header Dokumen:** Pembuangan duplikasi kata berturut-turut (`MESYUARAT MESYUARAT`), sekatan awalan berganda, penapisan *prompt echo*, dan *fallback* tajuk deskriptif daripada pembukaan mesyuarat (Turn 1) bagi tajuk terlalu pendek.
* **Seksyen 4 (Tindakan Susulan):**
  * Pemisahan sempadan ayat (`_split_sentences`) untuk membuang soalan peralihan topik (`Seterusnya,`, `Bagaimana pula...`) daripada bocor ke tugasan.
  * Perlindungan ayat pasif `"akan di..."` di `main.py`, `pdf_generator.py`, dan `docx_generator.py` supaya pengesahan pasif tidak terpotong menjadi kata kerja tunggal (cth. `"Dikongsikan"`).
  * Validator deterministik tugasan (`>= 4` perkataan, tiada kata kerja kosong) + keutamaan penggabungan delegasi aktif dengan tarikh sasaran paling spesifik.
  * Penangkapan tarikh akhir relatif Melayu & Inggeris (`minggu depan`, `minggu hadapan`, `bulan depan`, `esok`, `lusa`, `hujung minggu ini`, `akhir bulan`).
* **Seksyen 3 (Keputusan) & Seksyen 2 (Perbincangan):**
  * Penyekatan positif palsu `"bersetuju"` melibatkan entiti luar (`akaun/pelanggan/vendor yang bersetuju`).
  * Penangkapan peraturan larangan/kelulusan dalaman (`supaya tidak ... tanpa kelulusan`, `tidak dibenarkan ... tanpa kelulusan`, `had maksimum ... tanpa kelulusan`) serta pengesahan pengerusi (`Setuju.`).
  * Penambahbaikan `clean_third_person_pronouns()` bagi menghapuskan ganti nama tergantung `"Pihaknya"` di awal ayat.
* **Ujian & Pengesahan:** Suite ujian dinaikkan daripada 35 kepada **39 ujian lulus (100%)** bersama pengesahan *end-to-end* pada `qwen3:4b-instruct-2507-q4_K_M`.
